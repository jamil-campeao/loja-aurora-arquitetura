import ast
import pathlib
import unittest

from app.aplicacao.fechar_pedido import FecharPedido
from app.dominio.pedido import Item, Pedido, PedidoInvalido
from app.infraestrutura.memoria import EstoqueEmMemoria, PagamentoSimulado, RepositorioEmMemoria


def fechar():
    return FecharPedido(RepositorioEmMemoria(), EstoqueEmMemoria(), PagamentoSimulado())


class RegrasDoPedido(unittest.TestCase):
    def test_total(self):
        pedido = Pedido("ana", (Item("A", 2, 100), Item("B", 1, 50)))
        self.assertEqual(250, pedido.total_centavos)

    def test_pedido_vazio(self):
        with self.assertRaises(PedidoInvalido):
            Pedido("ana", ())

    def test_produto_repetido(self):
        with self.assertRaises(PedidoInvalido):
            Pedido("ana", (Item("A", 1, 100), Item("A", 1, 100)))

    def test_estado_final_nao_muda(self):
        pedido = Pedido("ana", (Item("A", 1, 100),))
        pedido.confirmar()
        with self.assertRaises(PedidoInvalido):
            pedido.recusar("pagamento_recusado")

    def test_recusa_libera_estoque(self):
        caso = fechar()
        pedido = caso.executar("ana", [("SKU-FONE", 3)], "tok_recusado")
        self.assertEqual("recusado", pedido.estado)
        self.assertEqual(100, caso.estoque.saldo["SKU-FONE"])


class RegraDeDependencia(unittest.TestCase):
    """As camadas internas não podem importar as externas nem o framework."""

    PROIBIDOS = {
        "dominio": ("app.aplicacao", "app.api", "app.infraestrutura", "fastapi", "pydantic"),
        "aplicacao": ("app.api", "app.infraestrutura", "fastapi", "pydantic"),
    }

    def test_importacoes(self):
        raiz = pathlib.Path(__file__).parent.parent / "app"
        for camada, proibidos in self.PROIBIDOS.items():
            for arquivo in (raiz / camada).glob("*.py"):
                for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
                    nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else (
                        [no.module] if isinstance(no, ast.ImportFrom) else [])
                    for nome in nomes:
                        self.assertFalse(nome.startswith(proibidos), f"{arquivo.name}: {nome}")


if __name__ == "__main__":
    unittest.main()
