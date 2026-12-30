"""Camada HTTP: traduz requisições para o caso de uso e erros para o mapa de erros."""

import base64
import hashlib
import json
import logging
import uuid

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.esquemas import NovoPedido, representar
from app.api.seguranca import Autenticador
from app.aplicacao import idempotencia, portas
from app.aplicacao.fechar_pedido import FecharPedido
from app.dominio.pedido import PedidoInvalido

log = logging.getLogger("pedidos")


class ErroAPI(Exception):
    def __init__(self, status, codigo, mensagem, cabecalhos=None, detalhes=None):
        self.status, self.codigo, self.mensagem = status, codigo, mensagem
        self.cabecalhos, self.detalhes = cabecalhos or {}, detalhes


def versao(texto: str) -> tuple:
    try:
        return tuple(int(parte) for parte in texto.split("."))
    except ValueError:
        raise ErroAPI(400, "requisicao_invalida", "X-App-Version inválido.")


def criar_app(autenticador: Autenticador, fechar: FecharPedido,
              registro: idempotencia.RegistroDeIdempotencia, versao_minima: str) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def erro(request, status, codigo, mensagem, cabecalhos=None, detalhes=None):
        request.state.codigo = codigo
        corpo = {"codigo": codigo, "mensagem": mensagem,
                 "correlacaoId": request.state.correlacao}
        if detalhes:
            corpo["detalhes"] = detalhes
        return JSONResponse(corpo, status, headers=cabecalhos)

    @app.middleware("http")
    async def registrar(request: Request, proximo):
        request.state.correlacao = request.headers.get("x-correlation-id") or str(uuid.uuid4())
        request.state.consumidor = request.state.pedido = request.state.codigo = None
        resposta = await proximo(request)
        if request.url.path != "/saude":
            log.info(json.dumps({
                "correlacaoId": request.state.correlacao, "metodo": request.method,
                "caminho": request.url.path, "status": resposta.status_code,
                "codigo": request.state.codigo, "consumidor": request.state.consumidor,
                "pedidoId": request.state.pedido}, ensure_ascii=False))
        return resposta

    @app.exception_handler(ErroAPI)
    async def tratar_erro(request: Request, e: ErroAPI):
        return erro(request, e.status, e.codigo, e.mensagem, e.cabecalhos, e.detalhes)

    @app.exception_handler(RequestValidationError)
    async def tratar_validacao(request: Request, e: RequestValidationError):
        detalhes = [{"campo": ".".join(str(p) for p in x["loc"]), "problema": x["msg"]}
                    for x in e.errors()]
        return erro(request, 400, "requisicao_invalida", "Requisição fora do contrato.",
                    detalhes=detalhes)

    def exigir(request: Request, escopo: str):
        consumidor = autenticador.identificar(request.headers.get("authorization"))
        if consumidor is None:
            # Só ocorre se alguém alcançar a API sem passar pelo gateway.
            raise ErroAPI(401, "nao_autenticado", "Credencial ausente ou inválida.")
        request.state.consumidor = consumidor.id
        if escopo not in consumidor.escopos:
            raise ErroAPI(403, "sem_permissao", "A credencial não permite esta operação.")
        app_versao = request.headers.get("x-app-version")
        if app_versao and versao(app_versao) < versao(versao_minima):
            raise ErroAPI(426, "atualizacao_obrigatoria", "Atualize o aplicativo para continuar.")
        return consumidor

    @app.get("/saude")
    def saude():
        return {"estado": "ok"}

    @app.post("/v1/pedidos")
    def criar_pedido(request: Request, corpo: NovoPedido,
                     idempotency_key: uuid.UUID = Header()):
        consumidor = exigir(request, "pedidos:escrever")
        chave = str(idempotency_key)
        impressao = hashlib.sha256(
            json.dumps(corpo.model_dump(), sort_keys=True).encode()).hexdigest()
        try:
            anterior = registro.iniciar(consumidor.id, chave, impressao)
        except idempotencia.ChaveReutilizada:
            raise ErroAPI(422, "chave_idempotencia_reutilizada",
                          "Esta chave já foi usada com outro conteúdo.")
        except idempotencia.EmAndamento:
            raise ErroAPI(409, "requisicao_em_andamento", "A requisição ainda está em andamento.")

        if anterior is None:
            try:
                pedido = fechar.executar(consumidor.id,
                                         [(i.sku, i.quantidade) for i in corpo.itens],
                                         corpo.tokenPagamento)
            except PedidoInvalido as e:
                registro.abandonar(consumidor.id, chave)
                raise ErroAPI(400, "requisicao_invalida", str(e))
            except portas.EstoqueInsuficiente:
                registro.abandonar(consumidor.id, chave)
                raise ErroAPI(409, "estoque_insuficiente", "Não há estoque suficiente.")
            except portas.DependenciaIndisponivel:
                registro.abandonar(consumidor.id, chave)
                raise ErroAPI(503, "dependencia_indisponivel",
                              "Não foi possível iniciar o pagamento.", {"Retry-After": "5"})
            except Exception:
                registro.abandonar(consumidor.id, chave)
                raise
            anterior = (pedido.id, pedido.estado, representar(pedido))
            registro.concluir(consumidor.id, chave, anterior)

        pedido_id, estado, representacao = anterior
        request.state.pedido = pedido_id
        if estado == "recusado":
            raise ErroAPI(422, "pagamento_recusado", "O pagamento foi recusado.")
        cabecalhos = {"Location": f"/v1/pedidos/{pedido_id}"}
        if estado == "confirmado":
            return JSONResponse(representacao, 201, headers=cabecalhos)
        cabecalhos["Retry-After"] = "5"
        return JSONResponse(representacao, 202, headers=cabecalhos)

    @app.get("/v1/pedidos")
    def listar_pedidos(request: Request, cursor: str | None = None,
                       limite: int = Query(20, ge=1, le=100)):
        consumidor = exigir(request, "pedidos:ler")
        visiveis = sorted(
            (p for p in fechar.repositorio.todos()
             if p.visivel_para(consumidor.id, consumidor.atendimento)),
            key=lambda p: (p.criado_em.isoformat(), p.id), reverse=True)
        if cursor:
            try:
                marco = tuple(json.loads(base64.urlsafe_b64decode(cursor.encode())))
                visiveis = [p for p in visiveis if (p.criado_em.isoformat(), p.id) < marco]
            except (ValueError, TypeError):
                raise ErroAPI(400, "requisicao_invalida", "Cursor inválido.")
        pagina = visiveis[:limite]
        corpo = {"dados": [representar(p) for p in pagina]}
        if len(visiveis) > limite:
            ultimo = [pagina[-1].criado_em.isoformat(), pagina[-1].id]
            corpo["proximoCursor"] = base64.urlsafe_b64encode(
                json.dumps(ultimo).encode()).decode()
        return corpo

    @app.get("/v1/pedidos/{pedido_id}")
    def consultar_pedido(request: Request, pedido_id: str):
        consumidor = exigir(request, "pedidos:ler")
        pedido = fechar.repositorio.buscar(pedido_id)
        if pedido is None or not pedido.visivel_para(consumidor.id, consumidor.atendimento):
            raise ErroAPI(404, "pedido_nao_encontrado", "Pedido não encontrado.")
        request.state.pedido = pedido.id
        return representar(pedido)

    return app
