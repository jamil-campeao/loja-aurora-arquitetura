"""Uma Idempotency-Key produz um único efeito por consumidor durante 24 horas."""

import threading
import time

VALIDADE_SEGUNDOS = 24 * 60 * 60


class ChaveReutilizada(Exception):
    pass


class EmAndamento(Exception):
    pass


class RegistroDeIdempotencia:
    """Em memória: serve a uma única instância da API."""

    def __init__(self, relogio=time.monotonic):
        self._relogio = relogio
        self._trava = threading.Lock()
        self._registros = {}

    def iniciar(self, consumidor: str, chave: str, impressao: str):
        """Devolve a resposta já registrada, ou None se a chave é nova."""
        with self._trava:
            registro = self._registros.get((consumidor, chave))
            if registro and registro["expira"] > self._relogio():
                if registro["impressao"] != impressao:
                    raise ChaveReutilizada()
                if registro["resposta"] is None:
                    raise EmAndamento()
                return registro["resposta"]
            self._registros[(consumidor, chave)] = {
                "impressao": impressao,
                "resposta": None,
                "expira": self._relogio() + VALIDADE_SEGUNDOS,
            }
            return None

    def concluir(self, consumidor: str, chave: str, resposta):
        with self._trava:
            self._registros[(consumidor, chave)]["resposta"] = resposta

    def abandonar(self, consumidor: str, chave: str):
        """Nada foi criado: a mesma chave pode ser usada de novo."""
        with self._trava:
            self._registros.pop((consumidor, chave), None)
