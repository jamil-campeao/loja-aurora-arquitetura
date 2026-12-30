"""Adaptadores em memória e pagamento simulado."""

import threading

from app.aplicacao import portas

CATALOGO = {"SKU-PANELA": (8990, 100), "SKU-FONE": (4990, 100), "SKU-ESGOTADO": (1990, 0)}


class RepositorioEmMemoria:
    def __init__(self):
        self._pedidos = {}

    def salvar(self, pedido):
        self._pedidos[pedido.id] = pedido

    def buscar(self, pedido_id):
        return self._pedidos.get(pedido_id)

    def todos(self):
        return list(self._pedidos.values())


class EstoqueEmMemoria:
    def __init__(self, catalogo=CATALOGO):
        self._precos = {sku: preco for sku, (preco, _) in catalogo.items()}
        self.saldo = {sku: saldo for sku, (_, saldo) in catalogo.items()}
        self._reservas = {}
        self._trava = threading.Lock()

    def preco(self, sku):
        return self._precos.get(sku)

    def reservar(self, pedido_id, quantidades):
        with self._trava:
            if any(self.saldo[sku] < qtd for sku, qtd in quantidades.items()):
                raise portas.EstoqueInsuficiente()
            for sku, qtd in quantidades.items():
                self.saldo[sku] -= qtd
            self._reservas[pedido_id] = quantidades

    def liberar(self, pedido_id):
        with self._trava:
            for sku, qtd in self._reservas.pop(pedido_id, {}).items():
                self.saldo[sku] += qtd


class PagamentoSimulado:
    """O token escolhe o resultado, para que cada caminho possa ser demonstrado."""

    def autorizar(self, pedido_id, centavos, token):
        if token == "tok_recusado":
            return portas.RECUSADO
        if token == "tok_lento":
            return portas.INDETERMINADO
        if token == "tok_indisponivel":
            raise portas.DependenciaIndisponivel()
        return portas.AUTORIZADO
