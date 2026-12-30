# Evidência — PoC 2

Execução de 2026-12-30, com os comandos do [README.md](README.md), a partir de um ambiente limpo.

| Exigência | Cenário da demonstração |
|---|---|
| Pagamento recusado com estoque liberado | 1 |
| Disjuntor aberto | 3 |
| Compensação em `requer_intervencao` | 4 |
| Mensagem repetida com uma só nota fiscal | 5 |
| Mensagem inválida na DLQ | 6 |

Os cenários 2 (última unidade) e 7 (nova tentativa) são complementares.

## Demonstração

```console
$ docker compose run --rm demo
== 1. Pagamento recusado: estoque liberado ==
     pedido bc956718-0bd7-40d4-a595-51f4821eba10: recusado
     trilha: pedido criado -> estoque reservado -> compensando: pagamento_recusado -> estoque liberado -> pedido recusado
     saldo antes: 10, depois: 10
[OK] pedido recusado e saldo restaurado

== 2. Última unidade disputada por 20 compras simultâneas ==
     confirmados: 1, recusados: 19, saldo: 0
[OK] uma única venda

== 3. Disjuntor: provedor lento ==
     chamada 1: pedido em_processamento, disjuntor fechado
     chamada 2: pedido em_processamento, disjuntor fechado
     chamada 3: pedido em_processamento, disjuntor fechado
     chamada 4: pedido em_processamento, disjuntor fechado
     chamada 5: pedido em_processamento, disjuntor aberto
     pedido 1d547576-c382-4591-9e42-cf87753d1189: recusado
     trilha: pedido criado -> estoque reservado -> compensando: dependencia_indisponivel -> estoque liberado -> pedido recusado
     6ª compra em 14 ms; chamadas ao provedor: 5
[OK] disjuntor aberto recusa sem chamar o provedor e devolve o estoque
     após a espera: disjuntor meio-aberto
     chamada de teste: pedido confirmado, disjuntor fechado
[OK] disjuntor fecha após o teste com sucesso

== 4. Compensação que falha: requer_intervencao ==
     cancelamento, tentativa 1: Indisponivel
     cancelamento, tentativa 2: Indisponivel
     cancelamento, tentativa 3: Indisponivel
     cancelamento, tentativa 4: Indisponivel
     cancelamento, tentativa 5: CircuitoAberto
     ALERTA: pedido 657fa03e-9a83-496c-88fc-4c9d3353fce9 requer intervenção
     pedido 657fa03e-9a83-496c-88fc-4c9d3353fce9: requer_intervencao
     trilha: pedido criado -> estoque reservado -> pagamento sem resposta no prazo -> compensando: prazo_esgotado -> cancelamento não concluído
[OK] pedido em requer_intervencao com o estoque ainda reservado
     -- provedor volta e uma pessoa retoma a compensação --
     pedido 657fa03e-9a83-496c-88fc-4c9d3353fce9: recusado
     trilha: pedido criado -> estoque reservado -> pagamento sem resposta no prazo -> compensando: prazo_esgotado -> cancelamento não concluído -> compensando: prazo_esgotado -> autorização cancelada -> estoque liberado -> pedido recusado
[OK] compensação concluída

== 5. Mensagem repetida: uma só nota fiscal ==
     pedido 68432ccb-f8ae-4ddf-98f1-ccf1c1b52365: republicados 1 evento(s)
     notas do pedido: 1
[OK] uma única nota fiscal

== 6. Mensagem inválida: DLQ ==
     causa registrada na DLQ: fora do contrato: 'dados' is a required property
[OK] mensagem inválida na DLQ

== 7. Falha temporária e definitiva do emissor ==
[OK] emitida após novas tentativas
     causa registrada na DLQ: emissor fora do ar após 5 tentativas
[OK] esgotadas as tentativas, vai para a DLQ sem nota

RESULTADO: todas as verificações passaram
```

## Log do consumidor

Trecho com a mensagem repetida, a inválida, as novas tentativas e a DLQ.

```console
$ docker compose logs nota-fiscal | grep -E "demo-|dlq|nova tentativa"
{"resultado": "emitida", "correlacaoId": "demo-correlacao-002", "eventoId": "9b4af979-6ca7-45ad-b456-b4802d0f4891", "pedidoId": "68432ccb-f8ae-4ddf-98f1-ccf1c1b52365", "tentativa": 1}
{"resultado": "duplicada", "correlacaoId": "demo-correlacao-002", "eventoId": "9b4af979-6ca7-45ad-b456-b4802d0f4891", "pedidoId": "68432ccb-f8ae-4ddf-98f1-ccf1c1b52365", "tentativa": 1}
{"resultado": "dlq", "causa": "fora do contrato: 'dados' is a required property"}
{"resultado": "nova tentativa", "esperaMs": 500, "correlacaoId": "d81ddb03-e2ce-47e6-ad65-ca8dbff435d2", "eventoId": "b4ad5d1f-3e51-483f-a080-8593c58a5d57", "pedidoId": "8597788b-4f4c-40df-adaf-83c523601f3b", "tentativa": 1}
{"resultado": "nova tentativa", "esperaMs": 1000, "correlacaoId": "d81ddb03-e2ce-47e6-ad65-ca8dbff435d2", "eventoId": "b4ad5d1f-3e51-483f-a080-8593c58a5d57", "pedidoId": "8597788b-4f4c-40df-adaf-83c523601f3b", "tentativa": 2}
{"resultado": "nova tentativa", "esperaMs": 500, "correlacaoId": "d27f0055-1f44-4bc0-8c18-ccd39beb7f4d", "eventoId": "65a208bb-88af-4fd4-a934-ccc2ef77594e", "pedidoId": "5626bdce-4dd4-4420-b4ae-838eae0d6ea8", "tentativa": 1}
{"resultado": "nova tentativa", "esperaMs": 1000, "correlacaoId": "d27f0055-1f44-4bc0-8c18-ccd39beb7f4d", "eventoId": "65a208bb-88af-4fd4-a934-ccc2ef77594e", "pedidoId": "5626bdce-4dd4-4420-b4ae-838eae0d6ea8", "tentativa": 2}
{"resultado": "nova tentativa", "esperaMs": 2000, "correlacaoId": "d27f0055-1f44-4bc0-8c18-ccd39beb7f4d", "eventoId": "65a208bb-88af-4fd4-a934-ccc2ef77594e", "pedidoId": "5626bdce-4dd4-4420-b4ae-838eae0d6ea8", "tentativa": 3}
{"resultado": "nova tentativa", "esperaMs": 4000, "correlacaoId": "d27f0055-1f44-4bc0-8c18-ccd39beb7f4d", "eventoId": "65a208bb-88af-4fd4-a934-ccc2ef77594e", "pedidoId": "5626bdce-4dd4-4420-b4ae-838eae0d6ea8", "tentativa": 4}
{"resultado": "dlq", "causa": "emissor fora do ar", "correlacaoId": "d27f0055-1f44-4bc0-8c18-ccd39beb7f4d", "eventoId": "65a208bb-88af-4fd4-a934-ccc2ef77594e", "pedidoId": "5626bdce-4dd4-4420-b4ae-838eae0d6ea8", "tentativa": 5}
```

## Testes

```console
$ docker compose run --rm --no-deps demo python -m unittest -v tests.test_saga
test_abre_e_volta_a_testar (tests.test_saga.Circuito.test_abre_e_volta_a_testar) ... ok
test_evento_repetido_uma_nota (tests.test_saga.Inbox.test_evento_repetido_uma_nota) ... ok
test_recusa_nao_gera_evento_e_libera_estoque (tests.test_saga.Saga.test_recusa_nao_gera_evento_e_libera_estoque) ... ok
test_ultima_unidade_vendida_uma_vez (tests.test_saga.Saga.test_ultima_unidade_vendida_uma_vez) ... ok

----------------------------------------------------------------------
Ran 4 tests in 0.224s

OK
```
