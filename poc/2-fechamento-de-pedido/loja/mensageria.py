"""Topologia do RabbitMQ (parte 6) e publicação com confirmação."""

import os
import time

import pika

TROCA = "loja.eventos"
CHAVE = "pedido.confirmado.v1"
FILA = "nota-fiscal.pedido-confirmado"
DLQ = "nota-fiscal.pedido-confirmado.dlq"
# Esperas entre as 5 tentativas. No desenho são 10 s, 30 s, 2 min e 10 min.
ESPERAS_MS = [int(x) for x in os.environ.get("ESPERAS_MS", "500,1000,2000,4000").split(",")]


def fila_de_espera(ms):
    return f"{FILA}.espera.{ms}ms"


def conectar():
    parametros = pika.URLParameters(os.environ["AMQP_URL"])
    for tentativa in range(30):
        try:
            conexao = pika.BlockingConnection(parametros)
            break
        except pika.exceptions.AMQPConnectionError:
            if tentativa == 29:
                raise
            time.sleep(1)
    canal = conexao.channel()
    canal.confirm_delivery()
    canal.exchange_declare(TROCA, "topic", durable=True)
    canal.queue_declare(DLQ, durable=True, arguments={"x-queue-type": "quorum"})
    canal.queue_declare(FILA, durable=True, arguments={
        "x-queue-type": "quorum",
        "x-dead-letter-exchange": "",
        "x-dead-letter-routing-key": DLQ})
    canal.queue_bind(FILA, TROCA, CHAVE)
    for ms in ESPERAS_MS:
        canal.queue_declare(fila_de_espera(ms), durable=True, arguments={
            "x-queue-type": "quorum", "x-message-ttl": ms,
            "x-dead-letter-exchange": "", "x-dead-letter-routing-key": FILA})
    return conexao, canal


def publicar(canal, troca, chave, corpo, cabecalhos=None):
    canal.basic_publish(troca, chave, corpo, pika.BasicProperties(
        content_type="application/json", delivery_mode=2, headers=cabecalhos or {}),
        mandatory=True)


def publicar_pendentes(banco, canal):
    """Publicador do outbox. Se cair antes de marcar, publica de novo."""
    pendentes = banco.consultar("SELECT evento_id, corpo FROM outbox WHERE publicado=0")
    for evento_id, corpo in pendentes:
        publicar(canal, TROCA, CHAVE, corpo)
        with banco.transacao() as con:
            con.execute("UPDATE outbox SET publicado=1 WHERE evento_id=?", (evento_id,))
    return len(pendentes)
