"""Nota fiscal: consumidor idempotente de PedidoConfirmado.v1."""

import json
import os
import sqlite3

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from loja import mensageria


def validador_do_contrato(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        contrato = yaml.safe_load(arquivo)
    return Draft202012Validator(
        {"$ref": "#/components/schemas/Envelope", "components": contrato["components"]},
        format_checker=FormatChecker())


class EmissorFora(Exception):
    pass


class EmissorSimulado:
    """O SKU escolhe a falha, para demonstrar a nova tentativa."""

    def __init__(self):
        self._falhas = {}

    def emitir(self, pedido_id, itens):
        sku = itens[0]["sku"]
        self._falhas[pedido_id] = self._falhas.get(pedido_id, 0) + 1
        if sku == "SKU-EMISSOR-INSTAVEL" and self._falhas[pedido_id] <= 2:
            raise EmissorFora("emissor fora do ar")
        if sku == "SKU-EMISSOR-FORA":
            raise EmissorFora("emissor fora do ar")
        return f"NF-{pedido_id[:8]}"  # o pedidoId é a chave de idempotência


class NotaFiscal:
    def __init__(self, caminho, emissor):
        self.caminho, self.emissor = str(caminho), emissor
        con = sqlite3.connect(self.caminho)
        con.execute("CREATE TABLE IF NOT EXISTS inbox(consumidor TEXT, evento_id TEXT,"
                    " PRIMARY KEY(consumidor, evento_id))")
        con.execute("CREATE TABLE IF NOT EXISTS notas(numero TEXT, pedido_id TEXT)")
        con.commit()
        con.close()

    def processar(self, evento):
        """Inbox e efeito na mesma transação. Devolve 'emitida' ou 'duplicada'."""
        con = sqlite3.connect(self.caminho, timeout=30, isolation_level=None)
        try:
            con.execute("BEGIN IMMEDIATE")
            try:
                con.execute("INSERT INTO inbox VALUES ('nota-fiscal', ?)", (evento["eventoId"],))
            except sqlite3.IntegrityError:
                con.execute("ROLLBACK")
                return "duplicada"
            try:
                pedido_id = evento["dados"]["pedidoId"]
                numero = self.emissor.emitir(pedido_id, evento["dados"]["itens"])
                con.execute("INSERT INTO notas VALUES (?,?)", (numero, pedido_id))
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise
            return "emitida"
        finally:
            con.close()


def log(**campos):
    print(json.dumps(campos, ensure_ascii=False), flush=True)


def tratar(canal, metodo, propriedades, corpo, nota, validador):
    tentativa = (propriedades.headers or {}).get("x-tentativa", 1)
    try:
        evento = json.loads(corpo)
        erros = [e.message for e in validador.iter_errors(evento)]
    except ValueError:
        erros = ["não é JSON"]
    if erros:
        causa = "fora do contrato: " + "; ".join(erros)
        mensageria.publicar(canal, "", mensageria.DLQ, corpo, {"causa": causa})
        log(resultado="dlq", causa=causa)
    else:
        campos = {"correlacaoId": evento["correlacaoId"], "eventoId": evento["eventoId"],
                  "pedidoId": evento["dados"]["pedidoId"], "tentativa": tentativa}
        try:
            log(resultado=nota.processar(evento), **campos)
        except EmissorFora as erro:
            if tentativa <= len(mensageria.ESPERAS_MS):
                ms = mensageria.ESPERAS_MS[tentativa - 1]
                mensageria.publicar(canal, "", mensageria.fila_de_espera(ms), corpo,
                                    {"x-tentativa": tentativa + 1})
                log(resultado="nova tentativa", esperaMs=ms, **campos)
            else:
                mensageria.publicar(canal, "", mensageria.DLQ, corpo,
                                    {"causa": f"{erro} após {tentativa} tentativas"})
                log(resultado="dlq", causa=str(erro), **campos)
    canal.basic_ack(metodo.delivery_tag)  # só depois do efeito ou do encaminhamento


def main():
    nota = NotaFiscal(os.environ["BANCO_NOTAS"], EmissorSimulado())
    validador = validador_do_contrato(os.environ["CONTRATO"])
    _, canal = mensageria.conectar()
    canal.basic_qos(prefetch_count=10)
    canal.basic_consume(mensageria.FILA, lambda c, m, p, b: tratar(c, m, p, b, nota, validador))
    open("/tmp/pronto", "w").close()
    log(resultado="consumidor pronto", fila=mensageria.FILA)
    canal.start_consuming()


if __name__ == "__main__":
    main()
