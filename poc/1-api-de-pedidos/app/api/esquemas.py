"""Formatos de entrada e saída definidos em docs/openapi.yaml."""

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from app.dominio.pedido import MAXIMO_DE_ITENS, Pedido


class ItemSolicitado(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str
    quantidade: StrictInt = Field(ge=1)


class Endereco(BaseModel):
    cep: str = Field(pattern=r"^\d{8}$")
    logradouro: str
    numero: str
    complemento: str | None = None
    cidade: str
    uf: str = Field(pattern=r"^[A-Z]{2}$")


class NovoPedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    itens: list[ItemSolicitado] = Field(min_length=1, max_length=MAXIMO_DE_ITENS)
    enderecoEntrega: Endereco
    tokenPagamento: str


def dinheiro(centavos: int) -> dict:
    return {"centavos": centavos, "moeda": "BRL"}


def representar(pedido: Pedido) -> dict:
    corpo = {
        "id": pedido.id,
        "estado": pedido.estado,
        "itens": [{"sku": i.sku, "quantidade": i.quantidade,
                   "precoUnitario": dinheiro(i.preco_centavos)} for i in pedido.itens],
        "total": dinheiro(pedido.total_centavos),
        "criadoEm": pedido.criado_em.isoformat(),
    }
    if pedido.motivo_recusa:
        corpo["motivoRecusa"] = pedido.motivo_recusa
    return corpo
