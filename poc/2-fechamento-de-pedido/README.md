# PoC 2 — Fechamento de pedido

SAGA orquestrada com estoque e pagamento simulados, outbox, e um consumidor idempotente de
[PedidoConfirmado.v1](../../docs/pedido-confirmado.yaml) com RabbitMQ. Sustenta o
[ADR-003](../../adr/ADR-003-servicos-e-dados.md) e o [ADR-005](../../adr/ADR-005-mensageria.md).
A saída de uma execução está em [evidencia.md](evidencia.md).

## Requisitos

Docker com Docker Compose.

## Executar

Nesta pasta:

```bash
docker compose up -d --build --wait
```

```bash
docker compose run --rm demo
```

```bash
docker compose logs nota-fiscal
```

```bash
docker compose run --rm --no-deps demo python -m unittest -v tests.test_saga
```

Para repetir do zero ou encerrar:

```bash
docker compose down -v
```

## Partes

```mermaid
flowchart LR
    demo["demo<br/>SAGA de Pedidos"] --> pedidos[("SQLite<br/>pedidos, estoque, outbox")]
    demo -->|publica o outbox| broker["RabbitMQ"]
    broker --> nota["nota-fiscal<br/>consumidor"] --> notas[("SQLite<br/>inbox, notas")]
    broker -.-> dlq["DLQ"]
```

| Arquivo | Conteúdo |
|---|---|
| `loja/saga.py` | Passos, compensações e outbox |
| `loja/resiliencia.py` | Prazo, nova tentativa e disjuntor |
| `loja/mensageria.py` | Exchange, filas, filas de espera, DLQ e publicador |
| `loja/consumidor.py` | Validação do contrato, inbox e emissão da nota |

## Diferenças em relação ao desenho

- Prazo do pagamento de 0,3 s (no desenho, 1,5 s) e disjuntor reaberto após 2 s (30 s).
- Esperas entre tentativas de 0,5, 1, 2 e 4 s (10 s, 30 s, 2 min e 10 min).
- O limite de 15 minutos pelo provedor é acionado pela demonstração.
- SQLite no lugar do PostgreSQL com um esquema por módulo.
- A SAGA e o publicador do outbox são chamados pela demonstração, sem um worker contínuo.

## O que esta PoC não faz

- Não retoma sozinha uma SAGA interrompida por queda do processo.
- Não consulta o provedor sobre um pagamento sem resposta.
- Pagamento e emissor de nota são simulados.
- A nota não consulta nome e endereço no módulo Pedidos.
- Só o consumidor de nota fiscal foi implementado.
- Usuário e senha do broker servem apenas a este ambiente local, sem portas publicadas e sem TLS.

## Origem do código

Escrito para este projeto, sem reaproveitar o código das ODAs.
