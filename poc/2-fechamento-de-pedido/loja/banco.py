"""SQLite do lado de Pedidos: pedidos, estoque, reservas, trilha da SAGA e outbox."""

import sqlite3
from contextlib import contextmanager

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pedidos(id TEXT PRIMARY KEY, estado TEXT, motivo TEXT,
    correlacao TEXT, sku TEXT, quantidade INTEGER, preco INTEGER);
CREATE TABLE IF NOT EXISTS trilha(n INTEGER PRIMARY KEY, pedido_id TEXT, passo TEXT);
CREATE TABLE IF NOT EXISTS estoque(sku TEXT PRIMARY KEY, disponivel INTEGER CHECK(disponivel >= 0),
    preco INTEGER);
CREATE TABLE IF NOT EXISTS reservas(pedido_id TEXT PRIMARY KEY, sku TEXT, quantidade INTEGER);
CREATE TABLE IF NOT EXISTS outbox(evento_id TEXT PRIMARY KEY, corpo TEXT, publicado INTEGER DEFAULT 0);
"""


class Banco:
    def __init__(self, caminho):
        self.caminho = str(caminho)
        with self.transacao() as con:
            for comando in ESQUEMA.split(";"):
                con.execute(comando)

    @contextmanager
    def transacao(self):
        con = sqlite3.connect(self.caminho, timeout=30, isolation_level=None)
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    def consultar(self, sql, *parametros):
        with self.transacao() as con:
            return con.execute(sql, parametros).fetchall()

    def repor(self, sku, quantidade, preco):
        with self.transacao() as con:
            con.execute("INSERT OR REPLACE INTO estoque VALUES (?,?,?)", (sku, quantidade, preco))

    def saldo(self, sku):
        return self.consultar("SELECT disponivel FROM estoque WHERE sku=?", sku)[0][0]
