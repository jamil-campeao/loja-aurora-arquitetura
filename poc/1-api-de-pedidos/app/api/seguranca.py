"""O gateway autentica; a API confere de novo a assinatura e decide a permissão."""

import json
from dataclasses import dataclass

import jwt


@dataclass(frozen=True)
class Consumidor:
    id: str
    escopos: frozenset
    atendimento: bool


class Autenticador:
    def __init__(self, caminho_segredos: str):
        with open(caminho_segredos, encoding="utf-8") as arquivo:
            self._segredos = json.load(arquivo)

    def identificar(self, autorizacao: str | None) -> Consumidor | None:
        if not autorizacao or not autorizacao.lower().startswith("bearer "):
            return None
        token = autorizacao.split(" ", 1)[1]
        try:
            emissor = jwt.decode(token, options={"verify_signature": False})["iss"]
            dados = jwt.decode(token, self._segredos[emissor], algorithms=["HS256"],
                               options={"require": ["exp", "sub", "iss"]})
        except (jwt.InvalidTokenError, KeyError):
            return None
        return Consumidor(dados["sub"], frozenset(dados.get("scope", "").split()),
                          dados.get("papel") == "atendimento")
