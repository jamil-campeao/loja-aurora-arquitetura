"""SAGA orquestrada do fechamento de pedido."""

import json
import uuid
from datetime import datetime, timezone

from loja.resiliencia import CircuitoAberto, Disjuntor, PrazoEsgotado, com_prazo, com_tentativas


class Orquestrador:
    def __init__(self, banco, pagamento, disjuntor=None, prazo=1.5, tentativas=5,
                 espera_base=1.0, avisar=lambda texto: None):
        self.banco, self.pagamento = banco, pagamento
        self.disjuntor = disjuntor or Disjuntor()
        self.prazo, self.tentativas, self.espera_base = prazo, tentativas, espera_base
        self.avisar = avisar

    def fechar(self, sku, quantidade, token, correlacao=None):
        pedido_id = str(uuid.uuid4())
        correlacao = correlacao or str(uuid.uuid4())
        with self.banco.transacao() as con:
            preco = con.execute("SELECT preco FROM estoque WHERE sku=?", (sku,)).fetchone()[0]
            con.execute("INSERT INTO pedidos VALUES (?,?,?,?,?,?,?)",
                        (pedido_id, "em_processamento", None, correlacao, sku, quantidade, preco))
            self._registrar(con, pedido_id, "pedido criado")

        if not self._reservar(pedido_id, sku, quantidade):
            self._mudar(pedido_id, "recusado", "recusado: sem estoque", "estoque_insuficiente")
            return pedido_id

        try:
            resultado = self.disjuntor.executar(lambda: com_prazo(
                lambda: self.pagamento.autorizar(pedido_id, preco * quantidade, token), self.prazo))
        except PrazoEsgotado:
            # Não se sabe se o provedor autorizou: nada é desfeito agora.
            self._mudar(pedido_id, "em_processamento", "pagamento sem resposta no prazo")
            return pedido_id
        except CircuitoAberto:
            self._compensar(pedido_id, "dependencia_indisponivel", cancelar_pagamento=False)
            return pedido_id

        if resultado == "recusado":
            self._compensar(pedido_id, "pagamento_recusado", cancelar_pagamento=False)
        else:
            self._confirmar(pedido_id)
        return pedido_id

    def expirar(self, pedido_id):
        """Acabou o limite de espera pelo provedor (15 minutos no desenho)."""
        if self.estado(pedido_id) == "em_processamento":
            self._compensar(pedido_id, "prazo_esgotado", cancelar_pagamento=True)

    def resolver(self, pedido_id):
        """Uma pessoa retoma a compensação que ficou pendente."""
        if self.estado(pedido_id) == "requer_intervencao":
            self._compensar(pedido_id, "prazo_esgotado", cancelar_pagamento=True)

    def estado(self, pedido_id):
        return self.banco.consultar("SELECT estado FROM pedidos WHERE id=?", pedido_id)[0][0]

    def trilha(self, pedido_id):
        return [p for (p,) in self.banco.consultar(
            "SELECT passo FROM trilha WHERE pedido_id=? ORDER BY n", pedido_id)]

    def _reservar(self, pedido_id, sku, quantidade):
        with self.banco.transacao() as con:
            # Atualização condicional e atômica: não há venda sem saldo.
            linhas = con.execute(
                "UPDATE estoque SET disponivel = disponivel - ? WHERE sku=? AND disponivel >= ?",
                (quantidade, sku, quantidade)).rowcount
            if linhas:
                con.execute("INSERT INTO reservas VALUES (?,?,?)", (pedido_id, sku, quantidade))
                self._registrar(con, pedido_id, "estoque reservado")
            return bool(linhas)

    def _liberar(self, pedido_id):
        with self.banco.transacao() as con:
            reserva = con.execute("SELECT sku, quantidade FROM reservas WHERE pedido_id=?",
                                  (pedido_id,)).fetchone()
            if reserva:  # idempotente: liberar de novo não devolve em dobro
                con.execute("UPDATE estoque SET disponivel = disponivel + ? WHERE sku=?",
                            (reserva[1], reserva[0]))
                con.execute("DELETE FROM reservas WHERE pedido_id=?", (pedido_id,))
                self._registrar(con, pedido_id, "estoque liberado")

    def _compensar(self, pedido_id, motivo, cancelar_pagamento):
        self._mudar(pedido_id, "compensando", f"compensando: {motivo}")
        if cancelar_pagamento:
            try:
                com_tentativas(
                    lambda: self.disjuntor.executar(lambda: com_prazo(
                        lambda: self.pagamento.cancelar(pedido_id), self.prazo)),
                    self.tentativas, self.espera_base,
                    lambda n, erro: self.avisar(
                        f"cancelamento, tentativa {n}: {type(erro).__name__}"))
            except Exception:
                self._mudar(pedido_id, "requer_intervencao", "cancelamento não concluído")
                self.avisar(f"ALERTA: pedido {pedido_id} requer intervenção")
                return
            with self.banco.transacao() as con:
                self._registrar(con, pedido_id, "autorização cancelada")
        self._liberar(pedido_id)
        self._mudar(pedido_id, "recusado", "pedido recusado", motivo)

    def _confirmar(self, pedido_id):
        """Estado e evento na mesma transação (outbox)."""
        with self.banco.transacao() as con:
            correlacao, sku, quantidade, preco = con.execute(
                "SELECT correlacao, sku, quantidade, preco FROM pedidos WHERE id=?",
                (pedido_id,)).fetchone()
            evento = {
                "eventoId": str(uuid.uuid4()), "tipo": "PedidoConfirmado.v1",
                "ocorridoEm": datetime.now(timezone.utc).isoformat(), "produtor": "pedidos",
                "correlacaoId": correlacao,
                "dados": {"pedidoId": pedido_id, "moeda": "BRL",
                          "totalCentavos": preco * quantidade,
                          "itens": [{"sku": sku, "quantidade": quantidade,
                                     "precoUnitarioCentavos": preco}]},
            }
            con.execute("UPDATE pedidos SET estado='confirmado' WHERE id=?", (pedido_id,))
            con.execute("INSERT INTO outbox(evento_id, corpo) VALUES (?,?)",
                        (evento["eventoId"], json.dumps(evento)))
            self._registrar(con, pedido_id, "pedido confirmado e evento no outbox")

    def _mudar(self, pedido_id, estado, passo, motivo=None):
        with self.banco.transacao() as con:
            con.execute("UPDATE pedidos SET estado=?, motivo=COALESCE(?, motivo) WHERE id=?",
                        (estado, motivo, pedido_id))
            self._registrar(con, pedido_id, passo)

    def _registrar(self, con, pedido_id, passo):
        con.execute("INSERT INTO trilha(pedido_id, passo) VALUES (?,?)", (pedido_id, passo))
