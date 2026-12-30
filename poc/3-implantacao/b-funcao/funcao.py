"""Função que gera a miniatura de uma imagem nova do catálogo. Não guarda estado."""

import io
import os
from urllib.parse import unquote_plus

import boto3
from PIL import Image

LADO = 200


def handler(evento, contexto=None):
    s3 = boto3.client("s3")
    destino = os.environ["BUCKET_MINIATURAS"]
    geradas = []
    for registro in evento.get("Records", []):
        bucket = registro["s3"]["bucket"]["name"]
        chave = unquote_plus(registro["s3"]["object"]["key"])  # a chave chega codificada
        original = s3.get_object(Bucket=bucket, Key=chave)["Body"].read()
        imagem = Image.open(io.BytesIO(original)).convert("RGB")
        imagem.thumbnail((LADO, LADO))
        saida = io.BytesIO()
        imagem.save(saida, "JPEG")
        # Mesma chave no destino: repetir o evento não duplica nada.
        s3.put_object(Bucket=destino, Key=chave, Body=saida.getvalue(), ContentType="image/jpeg")
        geradas.append(chave)
    return geradas
