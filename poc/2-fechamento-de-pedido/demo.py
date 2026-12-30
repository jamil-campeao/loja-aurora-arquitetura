"""Executa os cenários exigidos para a PoC 2."""

import json
import os
import sqlite3
import sys
import threading
import time

from loja import mensageria
from loja.banco import Banco
from loja.externos import PagamentoSimulado
from loja.resiliencia import Disjuntor
from loja.saga import Orquestrador

banco = Banco(os.environ["BANCO_PEDIDOS"])
falhas = []


def conferir(texto, condicao):
    print(f"[{'OK' if condicao else 'FALHOU'}] {texto}")
    if not condicao:
        falhas.append(texto)


def novo(pagamento=None, **opcoes):
    opcoes.setdefault("disjuntor", Disjuntor(limite=5, espera=2.0))
    return Orquestrador(banco, pagamento or PagamentoSimulado(), prazo=0.3, espera_base=0.05,
                        avisar=lambda t: print(f"     {t}"), **opcoes)


def mostrar(saga, pedido_id):
    print(f"     pedido {pedido_id}: {saga.estado(pedido_id)}")
    print("     trilha: " + " -> ".join(saga.trilha(pedido_id)))


def notas(pedido_id):
    con = sqlite3.connect(os.environ["BANCO_NOTAS"], timeout=30)
    try:
        return con.execute("SELECT COUNT(*) FROM notas WHERE pedido_id=?", (pedido_id,)).fetchone()[0]
    finally:
        con.close()


def aguardar(condicao, limite=30):
    fim = time.time() + limite
    while time.time() < fim:
        if condicao():
            return True
        time.sleep(0.2)
    return False


for sku, saldo in [("SKU-PANELA", 10), ("SKU-ULTIMO", 1), ("SKU-FONE", 50),
                   ("SKU-EMISSOR-INSTAVEL", 5), ("SKU-EMISSOR-FORA", 5)]:
    banco.repor(sku, saldo, 8990)
_, canal = mensageria.conectar()
canal.queue_purge(mensageria.DLQ)

print("== 1. Pagamento recusado: estoque liberado ==")
saga = novo()
antes = banco.saldo("SKU-PANELA")
pedido = saga.fechar("SKU-PANELA", 2, "tok_recusado")
mostrar(saga, pedido)
print(f"     saldo antes: {antes}, depois: {banco.saldo('SKU-PANELA')}")
conferir("pedido recusado e saldo restaurado",
         saga.estado(pedido) == "recusado" and banco.saldo("SKU-PANELA") == antes)

print("\n== 2. Última unidade disputada por 20 compras simultâneas ==")
saga = novo()
feitos = []
linhas = [threading.Thread(target=lambda: feitos.append(saga.fechar("SKU-ULTIMO", 1, "tok_ok")))
          for _ in range(20)]
for linha in linhas:
    linha.start()
for linha in linhas:
    linha.join()
estados = [saga.estado(p) for p in feitos]
print(f"     confirmados: {estados.count('confirmado')}, recusados: {estados.count('recusado')},"
      f" saldo: {banco.saldo('SKU-ULTIMO')}")
conferir("uma única venda", estados.count("confirmado") == 1 and len(estados) == 20)

print("\n== 3. Disjuntor: provedor lento ==")
provedor = PagamentoSimulado(demora=1.0)
saga = novo(provedor)
for numero in range(1, 6):
    pedido = saga.fechar("SKU-FONE", 1, "tok_lento")
    print(f"     chamada {numero}: pedido {saga.estado(pedido)}, disjuntor {saga.disjuntor.estado}")
antes, chamadas = banco.saldo("SKU-FONE"), provedor.chamadas
inicio = time.time()
pedido = saga.fechar("SKU-FONE", 1, "tok_ok")
decorrido = time.time() - inicio
mostrar(saga, pedido)
print(f"     6ª compra em {decorrido * 1000:.0f} ms; chamadas ao provedor: {provedor.chamadas}")
conferir("disjuntor aberto recusa sem chamar o provedor e devolve o estoque",
         saga.disjuntor.estado == "aberto" and provedor.chamadas == chamadas
         and banco.saldo("SKU-FONE") == antes and saga.estado(pedido) == "recusado")
time.sleep(2.1)
print(f"     após a espera: disjuntor {saga.disjuntor.estado}")
pedido = saga.fechar("SKU-FONE", 1, "tok_ok")
print(f"     chamada de teste: pedido {saga.estado(pedido)}, disjuntor {saga.disjuntor.estado}")
conferir("disjuntor fecha após o teste com sucesso", saga.disjuntor.estado == "fechado")

print("\n== 4. Compensação que falha: requer_intervencao ==")
provedor = PagamentoSimulado(demora=0.6)
provedor.cancelamento_fora_do_ar = True
saga = novo(provedor)
antes = banco.saldo("SKU-PANELA")
pedido = saga.fechar("SKU-PANELA", 1, "tok_lento")
time.sleep(0.5)  # o provedor autoriza depois do prazo
saga.expirar(pedido)
mostrar(saga, pedido)
conferir("pedido em requer_intervencao com o estoque ainda reservado",
         saga.estado(pedido) == "requer_intervencao" and banco.saldo("SKU-PANELA") == antes - 1)
print("     -- provedor volta e uma pessoa retoma a compensação --")
provedor.cancelamento_fora_do_ar = False
saga = novo(provedor)
saga.resolver(pedido)
mostrar(saga, pedido)
conferir("compensação concluída",
         saga.estado(pedido) == "recusado" and banco.saldo("SKU-PANELA") == antes
         and pedido not in provedor.autorizacoes)

# Os eventos das compras anteriores são publicados e consumidos antes dos próximos cenários.
mensageria.publicar_pendentes(banco, canal)

print("\n== 5. Mensagem repetida: uma só nota fiscal ==")
saga = novo()
pedido = saga.fechar("SKU-PANELA", 1, "tok_ok", "demo-correlacao-002")
mensageria.publicar_pendentes(banco, canal)
aguardar(lambda: notas(pedido) == 1)
with banco.transacao() as con:  # simula queda entre publicar e marcar o outbox
    con.execute("UPDATE outbox SET publicado=0 WHERE corpo LIKE ?", (f"%{pedido}%",))
print(f"     pedido {pedido}: republicados {mensageria.publicar_pendentes(banco, canal)} evento(s)")
time.sleep(2)
print(f"     notas do pedido: {notas(pedido)}")
conferir("uma única nota fiscal", notas(pedido) == 1)


def proxima_da_dlq():
    achada = []

    def buscar():
        metodo, propriedades, corpo = canal.basic_get(mensageria.DLQ, auto_ack=True)
        if metodo:
            achada.append((propriedades.headers or {}).get("causa", ""))
        return bool(metodo)

    aguardar(buscar)
    return achada[0] if achada else ""


print("\n== 6. Mensagem inválida: DLQ ==")
invalida = {"eventoId": "00000000-0000-4000-8000-000000000000", "tipo": "PedidoConfirmado.v1",
            "ocorridoEm": "2026-12-30T12:00:00Z", "produtor": "pedidos",
            "correlacaoId": "demo-invalida"}  # falta o campo obrigatório "dados"
mensageria.publicar(canal, mensageria.TROCA, mensageria.CHAVE, json.dumps(invalida))
causa = proxima_da_dlq()
print(f"     causa registrada na DLQ: {causa}")
conferir("mensagem inválida na DLQ", "dados" in causa)

print("\n== 7. Falha temporária e definitiva do emissor ==")
saga = novo()
pedido = saga.fechar("SKU-EMISSOR-INSTAVEL", 1, "tok_ok")
mensageria.publicar_pendentes(banco, canal)
conferir("emitida após novas tentativas", aguardar(lambda: notas(pedido) == 1))
pedido = saga.fechar("SKU-EMISSOR-FORA", 1, "tok_ok")
mensageria.publicar_pendentes(banco, canal)
causa = proxima_da_dlq()
print(f"     causa registrada na DLQ: {causa}")
conferir("esgotadas as tentativas, vai para a DLQ sem nota",
         "5 tentativas" in causa and notas(pedido) == 0)

print("\nRESULTADO: " + ("todas as verificações passaram" if not falhas else f"FALHAS: {falhas}"))
sys.exit(1 if falhas else 0)
