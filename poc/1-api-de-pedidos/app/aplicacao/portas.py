"""Interfaces que a aplicação exige da infraestrutura."""

from typing import Protocol

from app.dominio.pedido import Pedido

AUTORIZADO = "autorizado"
RECUSADO = "recusado"
INDETERMINADO = "indeterminado"


class DependenciaIndisponivel(Exception):
    pass


class EstoqueInsuficiente(Exception):
    pass


class Repositorio(Protocol):
    def salvar(self, pedido: Pedido) -> None: ...
    def buscar(self, pedido_id: str) -> Pedido | None: ...
    def todos(self) -> list[Pedido]: ...


class Estoque(Protocol):
    def preco(self, sku: str) -> int | None: ...
    def reservar(self, pedido_id: str, quantidades: dict[str, int]) -> None: ...
    def liberar(self, pedido_id: str) -> None: ...


class Pagamento(Protocol):
    def autorizar(self, pedido_id: str, centavos: int, token: str) -> str: ...
