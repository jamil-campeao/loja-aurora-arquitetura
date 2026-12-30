"""Cria os recursos no Moto e entrega à função os eventos que chegam à fila."""

import io
import json
import os
import sys
import time
from urllib.parse import unquote_plus

import boto3
from moto import mock_aws
from PIL import Image

import funcao

MAXIMO_DE_RECEBIMENTOS = 3
os.environ.update(AWS_DEFAULT_REGION="us-east-1", AWS_ACCESS_KEY_ID="teste",
                  AWS_SECRET_ACCESS_KEY="teste", BUCKET_MINIATURAS="catalogo-miniaturas")


def montar():
    s3, sqs = boto3.client("s3"), boto3.client("sqs")
    s3.create_bucket(Bucket="catalogo-imagens")
    s3.create_bucket(Bucket="catalogo-miniaturas")

    def arn(url):
        return sqs.get_queue_attributes(
            QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]

    dlq = sqs.create_queue(QueueName="miniaturas-dlq")["QueueUrl"]
    fila = sqs.create_queue(QueueName="miniaturas", Attributes={
        "VisibilityTimeout": "1",
        "RedrivePolicy": json.dumps({"deadLetterTargetArn": arn(dlq),
                                     "maxReceiveCount": MAXIMO_DE_RECEBIMENTOS})})["QueueUrl"]
    s3.put_bucket_notification_configuration(
        Bucket="catalogo-imagens",
        NotificationConfiguration={"QueueConfigurations": [
            {"QueueArn": arn(fila), "Events": ["s3:ObjectCreated:*"]}]})
    return s3, sqs, fila, dlq


def entregar(sqs, fila):
    """Faz o papel do mapeamento entre a fila e a função."""
    vazias = 0
    while vazias < 3:
        mensagens = sqs.receive_message(
            QueueUrl=fila, MaxNumberOfMessages=1,
            AttributeNames=["ApproximateReceiveCount"]).get("Messages", [])
        if not mensagens:
            vazias += 1
            time.sleep(1.2)
            continue
        vazias = 0
        mensagem = mensagens[0]
        evento = json.loads(mensagem["Body"])
        tentativa = mensagem["Attributes"]["ApproximateReceiveCount"]
        chaves = [unquote_plus(r["s3"]["object"]["key"]) for r in evento.get("Records", [])]
        try:
            geradas = funcao.handler(evento)
            sqs.delete_message(QueueUrl=fila, ReceiptHandle=mensagem["ReceiptHandle"])
            if geradas:
                print(f"     tentativa {tentativa}: miniatura gerada para {geradas}")
        except Exception as erro:  # sem apagar: a mensagem volta à fila
            print(f"     tentativa {tentativa}: falha em {chaves} ({type(erro).__name__})")


@mock_aws
def main():
    s3, sqs, fila, dlq = montar()
    falhas = []

    def conferir(texto, condicao):
        print(f"[{'OK' if condicao else 'FALHOU'}] {texto}")
        if not condicao:
            falhas.append(texto)

    print("== 1. Imagem nova gera miniatura ==")
    foto = io.BytesIO()
    Image.new("RGB", (1200, 800), (200, 80, 40)).save(foto, "JPEG")
    s3.put_object(Bucket="catalogo-imagens", Key="panelas/panela 24cm.jpg", Body=foto.getvalue())
    entregar(sqs, fila)
    objeto = s3.get_object(Bucket="catalogo-miniaturas", Key="panelas/panela 24cm.jpg")
    tamanho = Image.open(io.BytesIO(objeto["Body"].read())).size
    print(f"     original 1200x800, miniatura {tamanho[0]}x{tamanho[1]}")
    conferir("miniatura gerada", max(tamanho) == funcao.LADO)

    print("\n== 2. Arquivo corrompido vai para a DLQ ==")
    s3.put_object(Bucket="catalogo-imagens", Key="panelas/corrompida.jpg", Body=b"nao sou imagem")
    entregar(sqs, fila)
    mortas = sqs.receive_message(QueueUrl=dlq, MaxNumberOfMessages=10).get("Messages", [])
    chaves = [unquote_plus(json.loads(m["Body"])["Records"][0]["s3"]["object"]["key"])
              for m in mortas]
    print(f"     mensagens na DLQ: {len(mortas)} -> {chaves}")
    miniaturas = [o["Key"] for o in s3.list_objects_v2(Bucket="catalogo-miniaturas")["Contents"]]
    conferir("mensagem na DLQ e nenhuma miniatura para o arquivo corrompido",
             chaves == ["panelas/corrompida.jpg"] and miniaturas == ["panelas/panela 24cm.jpg"])

    print("\nRESULTADO: " + ("todas as verificações passaram" if not falhas else f"FALHAS: {falhas}"))
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
