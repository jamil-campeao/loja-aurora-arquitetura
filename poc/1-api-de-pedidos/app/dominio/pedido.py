"""Regras do pedido. Este módulo não conhece HTTP, banco nem framework."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

MAXIMO_DE_ITENS = 100

EM_PROCESSAMENTO = "em_processamento"
CONFIRMADO = "confirmado"
RECUSADO = "recusado"


class PedidoInvalido(Exception):
    pass


@dataclass(frozen=True)
class Item:
    sku: str
    quantidade: int
    preco_centavos: int

    def __post_init__(self):
        if self.quantidade < 1:
            raise PedidoInvalido("A quantidade deve ser de pelo menos 1.")
        if self.preco_centavos < 0:
            raise PedidoInvalido("O preço não pode ser negativo.")


@dataclass
class Pedido:
    cliente: str
    itens: tuple[Item, ...]
    id: str = field(default_factory=lambda: str(uuid4()))
    criado_em: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    estado: str = EM_PROCESSAMENTO
    motivo_recusa: str | None = None

    def __post_init__(self):
        if not self.itens:
            raise PedidoInvalido("O pedido precisa de ao menos um item.")
        if len(self.itens) > MAXIMO_DE_ITENS:
            raise PedidoInvalido(f"O pedido aceita no máximo {MAXIMO_DE_ITENS} itens.")
        if len({item.sku for item in self.itens}) != len(self.itens):
            raise PedidoInvalido("Cada produto deve aparecer uma única vez.")

    @property
    def total_centavos(self) -> int:
        return sum(item.quantidade * item.preco_centavos for item in self.itens)

    def confirmar(self):
        self._exigir_em_processamento()
        self.estado = CONFIRMADO

    def recusar(self, motivo: str):
        self._exigir_em_processamento()
        self.estado = RECUSADO
        self.motivo_recusa = motivo

    def visivel_para(self, cliente: str, atendimento: bool) -> bool:
        return atendimento or self.cliente == cliente

    def _exigir_em_processamento(self):
        if self.estado != EM_PROCESSAMENTO:
            raise PedidoInvalido(f"Pedido no estado '{self.estado}' não pode mudar.")
