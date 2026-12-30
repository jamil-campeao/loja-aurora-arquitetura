# PoC 1 — API de Pedidos

API em camadas que cumpre [docs/openapi.yaml](../../docs/openapi.yaml), atrás de um gateway Kong sem banco.
Sustenta o [ADR-002](../../adr/ADR-002-estilo-de-api.md). A saída de uma execução está em [evidencia.md](evidencia.md).

## Requisitos

Docker com Docker Compose. A porta 8000 precisa estar livre.

## Executar

Nesta pasta:

```bash
docker compose up -d --build --wait
```

```bash
docker compose run --rm demo
```

```bash
docker compose logs api
```

```bash
docker compose run --rm --no-deps demo python -m unittest -v tests.test_dominio
```

Para encerrar e apagar os segredos gerados:

```bash
docker compose down -v
```

Ao repetir a demonstração sem reiniciar, espere um minuto, para a cota do consumidor de teste zerar.

## Camadas

```mermaid
flowchart LR
    kong["Kong<br/>correlação, JWT, cota"] --> api["api<br/>HTTP, escopo, erros"] --> aplicacao["aplicacao<br/>fechamento, idempotência"] --> dominio["dominio<br/>regras do pedido"]
    infra["infraestrutura<br/>memória e simulações"] --> aplicacao
```

| Pasta | Conteúdo | Pode importar |
|---|---|---|
| `app/dominio` | Regras do pedido | Só a biblioteca padrão |
| `app/aplicacao` | Casos de uso e interfaces | `dominio` |
| `app/infraestrutura` | Adaptadores | `aplicacao` |
| `app/api` | Rotas, esquemas e segurança | `aplicacao`, `dominio` |

Um teste verifica que `dominio` e `aplicacao` não importam as camadas externas nem o framework.

## Segredos

Os segredos dos consumidores são gerados a cada ambiente novo e ficam em um volume do Docker. Nenhum está no repositório.

## O que esta PoC não faz

- Os dados ficam em memória: reiniciar a API apaga pedidos e chaves de idempotência, e só funciona com uma instância.
- Estoque e pagamento são simulados. O token escolhe o resultado (`tok_aprovado`, `tok_recusado`, `tok_lento`, `tok_indisponivel`).
- Um pedido em `em_processamento` não é concluído depois. A SAGA é o assunto da PoC 2.
- Os tokens são assinados pela própria demonstração; não há servidor de identidade.
- A comunicação é HTTP local, sem TLS.
- Não há teste de carga: a meta de latência do cenário Q1 não foi medida.

## Origem do código

Escrito para este projeto, sem reaproveitar o código das ODAs.
