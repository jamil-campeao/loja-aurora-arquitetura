"""Exercita a API pelo gateway e confere cada resposta contra docs/openapi.yaml."""

import json
import sys
import time
import uuid

import httpx
import jwt
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate
from openapi_spec_validator.readers import read_from_filename
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

CONTRATO = "/contrato/openapi.yaml"
spec, _ = read_from_filename(CONTRATO)
registro = Registry().with_resource(
    "urn:contrato", Resource(contents=spec, specification=DRAFT202012))
segredos = json.load(open("/gerado/segredos.json", encoding="utf-8"))
http = httpx.Client(base_url="http://gateway:8000", timeout=10)
falhas, conferidas = [], 0

LER_E_ESCREVER = "pedidos:ler pedidos:escrever"


def token(nome, escopo=LER_E_ESCREVER, papel=None, segredo=None):
    dados = {"iss": nome, "sub": nome, "scope": escopo, "exp": int(time.time()) + 300}
    if papel:
        dados["papel"] = papel
    return {"Authorization": "Bearer " + jwt.encode(dados, segredo or segredos[nome], "HS256")}


def resolver(objeto):
    while "$ref" in objeto:
        alvo = spec
        for parte in objeto["$ref"][2:].split("/"):
            alvo = alvo[parte]
        objeto = alvo
    return objeto


def conferir_contrato(metodo, rota, resposta):
    """Status, cabeçalhos e corpo precisam estar declarados no contrato."""
    global conferidas
    declaradas = spec["paths"][rota][metodo.lower()]["responses"]
    status = str(resposta.status_code)
    if status not in declaradas:
        return f"status {status} não declarado"
    declarada = resolver(declaradas[status])
    for cabecalho in declarada.get("headers", {}):
        if cabecalho.lower() not in resposta.headers:
            return f"cabeçalho {cabecalho} ausente"
    ref = declarada["content"]["application/json"]["schema"]["$ref"]
    validador = Draft202012Validator({"$ref": "urn:contrato" + ref}, registry=registro,
                                     format_checker=FormatChecker())
    erros = [e.message for e in validador.iter_errors(resposta.json())]
    conferidas += 1
    return "; ".join(erros)


def chamar(titulo, esperado, metodo, rota, caminho=None, **kwargs):
    r = http.request(metodo, "/v1" + (caminho or rota), **kwargs)
    problema = conferir_contrato(metodo, rota, r)
    ok = r.status_code == esperado and not problema
    if not ok:
        falhas.append(titulo)
    corpo = r.json()
    resumo = corpo.get("codigo") or corpo.get("message") or corpo.get("estado") \
        or f"{len(corpo.get('dados', []))} pedido(s)"
    print(f"[{'OK' if ok else 'FALHOU'}] {titulo}: {metodo} {r.status_code} {resumo}"
          + (f" | contrato: {problema}" if problema else ""))
    return r


def novo_pedido(sku="SKU-PANELA", quantidade=1, pagamento="tok_aprovado"):
    return {"itens": [{"sku": sku, "quantidade": quantidade}],
            "enderecoEntrega": {"cep": "01001000", "logradouro": "Rua de Teste",
                                "numero": "10", "cidade": "São Paulo", "uf": "SP"},
            "tokenPagamento": pagamento}


def cabecalhos(base, chave=None, **extra):
    return {**base, "Idempotency-Key": chave or str(uuid.uuid4()), **extra}


ana, bruno = token("cliente_ana"), token("cliente_bruno")

print("== 1. Contrato ==")
validate(spec)
print(f"[OK] openapi.yaml é um documento OpenAPI {spec['openapi']} válido")

print("\n== 2. Pedido e Idempotency-Key ==")
chave = str(uuid.uuid4())
primeiro = chamar("criação", 201, "POST", "/pedidos",
                  json=novo_pedido(), headers=cabecalhos(ana, chave))
repetido = chamar("mesma chave (clique duplo)", 201, "POST", "/pedidos",
                  json=novo_pedido(), headers=cabecalhos(ana, chave))
mesmo = primeiro.json()["id"] == repetido.json()["id"]
print(f"     pedido 1: {primeiro.json()['id']}\n     pedido 2: {repetido.json()['id']}")
lista = chamar("listagem", 200, "GET", "/pedidos", headers=ana)
if not mesmo or len(lista.json()["dados"]) != 1:
    falhas.append("idempotência")
print(f"[{'OK' if mesmo else 'FALHOU'}] as duas respostas trazem o mesmo pedido")
chamar("mesma chave, outro corpo", 422, "POST", "/pedidos",
       json=novo_pedido(quantidade=2), headers=cabecalhos(ana, chave))

print("\n== 3. 401, 403, 429 e 200 ==")
chamar("sem credencial", 401, "GET", "/pedidos")
chamar("assinatura inválida", 401, "GET", "/pedidos",
       headers=token("cliente_ana", segredo="x" * 64))
chamar("atendimento tentando comprar", 403, "POST", "/pedidos", json=novo_pedido(),
       headers=cabecalhos(token("atendimento", "pedidos:ler", "atendimento")))
chamar("atendimento consultando", 200, "GET", "/pedidos/{pedidoId}",
       f"/pedidos/{primeiro.json()['id']}",
       headers=token("atendimento", "pedidos:ler", "atendimento"))
limitado = token("parceiro_limitado")
# Até 7 chamadas, para o caso de a janela de um minuto virar no meio.
for numero in range(1, 8):
    r = http.get("/v1/pedidos", headers=limitado)
    problema = conferir_contrato("GET", "/pedidos", r)
    print(f"     chamada {numero} com cota de 3/min: {r.status_code}"
          + (f" Retry-After={r.headers.get('retry-after')}" if r.status_code == 429 else "")
          + (f" | contrato: {problema}" if problema else ""))
    if r.status_code == 429:
        break
if r.status_code != 429 or problema:
    falhas.append("limite de tráfego")

print("\n== 4. Demais caminhos do mapa de erros ==")
chamar("pagamento demorado", 202, "POST", "/pedidos",
       json=novo_pedido(pagamento="tok_lento"), headers=cabecalhos(ana))
chamar("pagamento recusado", 422, "POST", "/pedidos",
       json=novo_pedido(pagamento="tok_recusado"), headers=cabecalhos(ana))
chamar("item esgotado", 409, "POST", "/pedidos",
       json=novo_pedido("SKU-ESGOTADO"), headers=cabecalhos(ana))
chamar("pagamento fora do ar", 503, "POST", "/pedidos",
       json=novo_pedido(pagamento="tok_indisponivel"), headers=cabecalhos(ana))
chamar("campo fora do contrato", 400, "POST", "/pedidos",
       json={**novo_pedido(), "cartao": "x"}, headers=cabecalhos(ana))
chamar("aplicativo antigo", 426, "GET", "/pedidos", headers={**bruno, "X-App-Version": "1.9.0"})
chamar("pedido de outro cliente", 404, "GET", "/pedidos/{pedidoId}",
       f"/pedidos/{primeiro.json()['id']}", headers=bruno)

print("\n== 5. Correlação ==")
r = chamar("com identificador do cliente", 201, "POST", "/pedidos", json=novo_pedido("SKU-FONE"),
           headers=cabecalhos(ana, **{"X-Correlation-Id": "demo-correlacao-001"}))
print(f"     X-Correlation-Id devolvido: {r.headers.get('x-correlation-id')}")
if r.headers.get("x-correlation-id") != "demo-correlacao-001":
    falhas.append("correlação")

print(f"\nRespostas conferidas contra o contrato: {conferidas}")
print("RESULTADO: " + ("todas as verificações passaram" if not falhas else f"FALHAS: {falhas}"))
sys.exit(1 if falhas else 0)
