"""Prazo, nova tentativa e disjuntor (parte 4 do documento)."""

import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as PrazoDoFuturo


class PrazoEsgotado(Exception):
    """O resultado é desconhecido: a chamada pode ter sido executada."""


class CircuitoAberto(Exception):
    """A chamada nem foi feita."""


class Disjuntor:
    def __init__(self, limite=5, espera=30.0, relogio=time.monotonic):
        self.limite, self.espera, self._relogio = limite, espera, relogio
        self._trava = threading.Lock()
        self._falhas = 0
        self._aberto_em = None
        self._em_teste = False

    @property
    def estado(self):
        if self._aberto_em is None:
            return "fechado"
        if self._relogio() - self._aberto_em >= self.espera:
            return "meio-aberto"
        return "aberto"

    def executar(self, chamada):
        with self._trava:
            estado = self.estado
            if estado == "aberto" or (estado == "meio-aberto" and self._em_teste):
                raise CircuitoAberto()
            self._em_teste = estado == "meio-aberto"
        try:
            resultado = chamada()
        except Exception:
            with self._trava:
                self._falhas += 1
                if self._em_teste or self._falhas >= self.limite:
                    self._aberto_em = self._relogio()
                self._em_teste = False
            raise
        with self._trava:
            self._falhas, self._aberto_em, self._em_teste = 0, None, False
        return resultado


_executor = ThreadPoolExecutor(max_workers=20)


def com_prazo(chamada, segundos):
    futuro = _executor.submit(chamada)
    try:
        return futuro.result(timeout=segundos)
    except PrazoDoFuturo:
        raise PrazoEsgotado()


def com_tentativas(chamada, tentativas, espera_base, avisar=lambda n, erro: None):
    """Espera exponencial com variação aleatória. Use só em operação idempotente."""
    for numero in range(1, tentativas + 1):
        try:
            return chamada()
        except Exception as erro:
            avisar(numero, erro)
            if numero == tentativas:
                raise
            time.sleep(espera_base * 2 ** (numero - 1) * random.uniform(0.5, 1.0))
