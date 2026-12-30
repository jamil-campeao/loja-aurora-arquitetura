"""Composição: único ponto que liga as camadas."""

import logging
import os

from app.api.rotas import criar_app
from app.api.seguranca import Autenticador
from app.aplicacao.fechar_pedido import FecharPedido
from app.aplicacao.idempotencia import RegistroDeIdempotencia
from app.infraestrutura.memoria import EstoqueEmMemoria, PagamentoSimulado, RepositorioEmMemoria

logging.basicConfig(level=logging.INFO, format="%(message)s")

app = criar_app(
    Autenticador(os.environ["ARQUIVO_SEGREDOS"]),
    FecharPedido(RepositorioEmMemoria(), EstoqueEmMemoria(), PagamentoSimulado()),
    RegistroDeIdempotencia(),
    os.environ.get("VERSAO_MINIMA_APP", "2.0.0"),
)
