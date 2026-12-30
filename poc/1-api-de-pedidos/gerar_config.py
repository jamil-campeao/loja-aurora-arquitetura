"""Gera segredos aleatórios e o kong.yml em um volume. Nada disso vai para o Git."""

import json
import secrets
from pathlib import Path
from string import Template

DESTINO = Path("/gerado")
CONSUMIDORES = ["cliente_ana", "cliente_bruno", "atendimento", "parceiro_limitado"]

if (DESTINO / "segredos.json").exists():
    print("Configuração já existe.")
else:
    segredos = {nome: secrets.token_hex(32) for nome in CONSUMIDORES}
    modelo = Template(Path("kong.template.yml").read_text(encoding="utf-8"))
    (DESTINO / "kong.yml").write_text(modelo.substitute(segredos), encoding="utf-8")
    (DESTINO / "segredos.json").write_text(json.dumps(segredos), encoding="utf-8")
    print("Configuração gerada.")
