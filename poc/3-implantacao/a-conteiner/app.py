"""API mínima para demonstrar prontidão, vitalidade e encerramento."""

import json
import os
import signal
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSAO = os.environ.get("VERSAO", "desconhecida")
encerrando = threading.Event()


class Rotas(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/vivo":
            # Vitalidade: só o próprio processo. Dependências externas não entram aqui.
            self._responder(200, {"estado": "vivo"})
        elif self.path == "/pronto":
            pronto = not encerrando.is_set()
            self._responder(200 if pronto else 503, {"pronto": pronto})
        elif self.path == "/versao":
            self._responder(200, {"versao": VERSAO, "pod": socket.gethostname()})
        else:
            self._responder(404, {})

    def _responder(self, status, corpo):
        dados = json.dumps(corpo).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *_):
        pass


servidor = ThreadingHTTPServer(("0.0.0.0", 8000), Rotas)


def encerrar(*_):
    print("SIGTERM recebido: encerrando", flush=True)
    encerrando.set()
    threading.Thread(target=servidor.shutdown).start()


signal.signal(signal.SIGTERM, encerrar)
print(f"API versão {VERSAO} ouvindo na porta 8000", flush=True)
servidor.serve_forever()
servidor.server_close()
