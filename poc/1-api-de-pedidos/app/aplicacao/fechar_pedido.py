"""Caso de uso de fechamento. A SAGA completa é o assunto da PoC 2."""

from app.aplicacao import portas
from app.dominio.pedido import Item, Pedido, PedidoInvalido


class FecharPedido:
    def __init__(self, repositorio: portas.Repositorio, estoque: portas.Estoque,
                 pagamento: portas.Pagamento):
        self.repositorio = repositorio
        self.estoque = estoque
        self.pagamento = pagamento

    def executar(self, cliente: str, solicitados: list[tuple[str, int]], token: str) -> Pedido:
        itens = []
        for sku, quantidade in solicitados:
            preco = self.estoque.preco(sku)
            if preco is None:
                raise PedidoInvalido(f"Produto desconhecido: {sku}.")
            itens.append(Item(sku, quantidade, preco))
        pedido = Pedido(cliente=cliente, itens=tuple(itens))

        self.estoque.reservar(pedido.id, {i.sku: i.quantidade for i in pedido.itens})
        try:
            resultado = self.pagamento.autorizar(pedido.id, pedido.total_centavos, token)
        except portas.DependenciaIndisponivel:
            self.estoque.liberar(pedido.id)
            raise

        if resultado == portas.AUTORIZADO:
            pedido.confirmar()
        elif resultado == portas.RECUSADO:
            self.estoque.liberar(pedido.id)
            pedido.recusar("pagamento_recusado")
        # Indeterminado: mantém a reserva e o estado em processamento.

        self.repositorio.salvar(pedido)
        return pedido
