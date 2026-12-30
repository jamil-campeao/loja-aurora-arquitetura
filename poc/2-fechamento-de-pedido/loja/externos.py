"""Provedor de pagamento simulado."""

import time


class Indisponivel(Exception):
    pass


class PagamentoSimulado:
    def __init__(self, demora=1.0):
        self.demora = demora
        self.cancelamento_fora_do_ar = False
        self.chamadas = 0
        self.autorizacoes = set()

    def autorizar(self, pedido_id, centavos, token):
        self.chamadas += 1
        if token == "tok_recusado":
            return "recusado"
        if token == "tok_lento":
            time.sleep(self.demora)
        self.autorizacoes.add(pedido_id)
        return "autorizado"

    def cancelar(self, pedido_id):
        if self.cancelamento_fora_do_ar:
            raise Indisponivel("provedor fora do ar")
        self.autorizacoes.discard(pedido_id)
