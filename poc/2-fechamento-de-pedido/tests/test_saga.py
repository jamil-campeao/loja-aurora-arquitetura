import tempfile
import threading
import unittest
from pathlib import Path

from loja.banco import Banco
from loja.consumidor import EmissorSimulado, NotaFiscal
from loja.externos import PagamentoSimulado
from loja.resiliencia import CircuitoAberto, Disjuntor
from loja.saga import Orquestrador


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.banco = Banco(Path(self.pasta.name) / "pedidos.db")
        self.banco.repor("A", 1, 100)

    def tearDown(self):
        self.pasta.cleanup()


class Saga(Base):
    def test_recusa_nao_gera_evento_e_libera_estoque(self):
        saga = Orquestrador(self.banco, PagamentoSimulado())
        pedido = saga.fechar("A", 1, "tok_recusado")
        self.assertEqual("recusado", saga.estado(pedido))
        self.assertEqual(1, self.banco.saldo("A"))
        self.assertEqual([], self.banco.consultar("SELECT * FROM outbox"))

    def test_ultima_unidade_vendida_uma_vez(self):
        saga = Orquestrador(self.banco, PagamentoSimulado())
        linhas = [threading.Thread(target=saga.fechar, args=("A", 1, "tok_ok")) for _ in range(10)]
        for linha in linhas:
            linha.start()
        for linha in linhas:
            linha.join()
        self.assertEqual(1, len(self.banco.consultar("SELECT * FROM outbox")))
        self.assertEqual(0, self.banco.saldo("A"))


class Circuito(unittest.TestCase):
    def test_abre_e_volta_a_testar(self):
        agora = [0.0]
        disjuntor = Disjuntor(limite=2, espera=10, relogio=lambda: agora[0])

        def falhar():
            raise RuntimeError()

        for _ in range(2):
            with self.assertRaises(RuntimeError):
                disjuntor.executar(falhar)
        with self.assertRaises(CircuitoAberto):
            disjuntor.executar(lambda: 1)
        agora[0] = 11
        self.assertEqual(1, disjuntor.executar(lambda: 1))
        self.assertEqual("fechado", disjuntor.estado)


class Inbox(Base):
    def test_evento_repetido_uma_nota(self):
        nota = NotaFiscal(Path(self.pasta.name) / "notas.db", EmissorSimulado())
        evento = {"eventoId": "e1", "dados": {"pedidoId": "p1", "itens": [{"sku": "A"}]}}
        self.assertEqual("emitida", nota.processar(evento))
        self.assertEqual("duplicada", nota.processar(evento))


if __name__ == "__main__":
    unittest.main()
