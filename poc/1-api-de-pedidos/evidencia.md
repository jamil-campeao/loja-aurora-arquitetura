# Evidência — PoC 1

Execução de 2026-12-30, com os comandos do [README.md](README.md), a partir de um ambiente limpo.

## Demonstração

Cobre contrato validado, mesmo pedido para a mesma `Idempotency-Key`, respostas 401, 403, 429 e 200 e correlação.

```console
$ docker compose run --rm demo
== 1. Contrato ==
[OK] openapi.yaml é um documento OpenAPI 3.1.0 válido

== 2. Pedido e Idempotency-Key ==
[OK] criação: POST 201 confirmado
[OK] mesma chave (clique duplo): POST 201 confirmado
     pedido 1: e8d6deca-60ff-40a8-b40f-021cf4afd7c3
     pedido 2: e8d6deca-60ff-40a8-b40f-021cf4afd7c3
[OK] listagem: GET 200 1 pedido(s)
[OK] as duas respostas trazem o mesmo pedido
[OK] mesma chave, outro corpo: POST 422 chave_idempotencia_reutilizada

== 3. 401, 403, 429 e 200 ==
[OK] sem credencial: GET 401 Unauthorized
[OK] assinatura inválida: GET 401 Invalid signature
[OK] atendimento tentando comprar: POST 403 sem_permissao
[OK] atendimento consultando: GET 200 confirmado
     chamada 1 com cota de 3/min: 200
     chamada 2 com cota de 3/min: 200
     chamada 3 com cota de 3/min: 200
     chamada 4 com cota de 3/min: 429 Retry-After=58

== 4. Demais caminhos do mapa de erros ==
[OK] pagamento demorado: POST 202 em_processamento
[OK] pagamento recusado: POST 422 pagamento_recusado
[OK] item esgotado: POST 409 estoque_insuficiente
[OK] pagamento fora do ar: POST 503 dependencia_indisponivel
[OK] campo fora do contrato: POST 400 requisicao_invalida
[OK] aplicativo antigo: GET 426 atualizacao_obrigatoria
[OK] pedido de outro cliente: GET 404 pedido_nao_encontrado

== 5. Correlação ==
[OK] com identificador do cliente: POST 201 confirmado
     X-Correlation-Id devolvido: demo-correlacao-001

Respostas conferidas contra o contrato: 20
RESULTADO: todas as verificações passaram
```

## Correlação no log

O identificador enviado pelo cliente atravessa o gateway e aparece no log da API, junto do pedido.

```console
$ docker compose logs api | grep demo-correlacao-001
{"correlacaoId": "demo-correlacao-001", "metodo": "POST", "caminho": "/v1/pedidos", "status": 201, "codigo": null, "consumidor": "cliente_ana", "pedidoId": "eeb64a52-7f73-4656-a8c9-6eabe6ee2bfe"}
```

Primeiras linhas do log, com o identificador gerado pelo gateway:

```console
$ docker compose logs api | grep -m4 correlacaoId
{"correlacaoId": "a48b7f61-0add-40e6-b700-d8c339a3b69e", "metodo": "POST", "caminho": "/v1/pedidos", "status": 201, "codigo": null, "consumidor": "cliente_ana", "pedidoId": "e8d6deca-60ff-40a8-b40f-021cf4afd7c3"}
{"correlacaoId": "3f8b8d2b-cda1-404f-8c74-3eef43c3561c", "metodo": "POST", "caminho": "/v1/pedidos", "status": 201, "codigo": null, "consumidor": "cliente_ana", "pedidoId": "e8d6deca-60ff-40a8-b40f-021cf4afd7c3"}
{"correlacaoId": "b4a55bf4-62fa-4dcd-993d-70d92b5d279b", "metodo": "GET", "caminho": "/v1/pedidos", "status": 200, "codigo": null, "consumidor": "cliente_ana", "pedidoId": null}
{"correlacaoId": "fd08a40c-92e6-437a-8baf-993af9ef9dff", "metodo": "POST", "caminho": "/v1/pedidos", "status": 422, "codigo": "chave_idempotencia_reutilizada", "consumidor": "cliente_ana", "pedidoId": null}
```

Requisições recusadas pelo gateway (401 e 429) não chegam à API e, por isso, não aparecem neste log.

## Testes de domínio e de dependência entre camadas

```console
$ docker compose run --rm --no-deps demo python -m unittest -v tests.test_dominio
test_importacoes (tests.test_dominio.RegraDeDependencia.test_importacoes) ... ok
test_estado_final_nao_muda (tests.test_dominio.RegrasDoPedido.test_estado_final_nao_muda) ... ok
test_pedido_vazio (tests.test_dominio.RegrasDoPedido.test_pedido_vazio) ... ok
test_produto_repetido (tests.test_dominio.RegrasDoPedido.test_produto_repetido) ... ok
test_recusa_libera_estoque (tests.test_dominio.RegrasDoPedido.test_recusa_libera_estoque) ... ok
test_total (tests.test_dominio.RegrasDoPedido.test_total) ... ok

----------------------------------------------------------------------
Ran 6 tests in 0.003s

OK
```
