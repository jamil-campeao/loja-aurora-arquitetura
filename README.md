# Loja Aurora - arquitetura do backend

Projeto integrador da disciplina de Arquitetura de Software: nova arquitetura do backend de uma varejista on-line, com documento em sete partes, seis ADRs e três provas de conceito.

**Em resumo:** monólito modular executado como API e worker, APIs REST com OpenAPI atrás de um gateway, PostgreSQL com um esquema por módulo, SAGA orquestrada no fechamento do pedido, eventos em RabbitMQ com outbox e inbox, e Kubernetes gerenciado em São Paulo.

## Documento de arquitetura

| Parte | Assunto | Decisão |
|---|---|---|
| [1. Contexto e qualidade](docs/1-contexto-e-qualidade.md) | Contexto, incidentes e cenários de qualidade | — |
| [2. Estilo e estrutura](docs/2-estilo-e-estrutura.md) | Monólito modular e pipes and filters | [ADR-001](adr/ADR-001-estilo-inicial.md) |
| [3. APIs e integrações](docs/3-apis-e-integracoes.md) | Consumidores, contrato, erros e adaptadores | [ADR-002](adr/ADR-002-estilo-de-api.md) |
| [4. Serviços e dados](docs/4-servicos-e-dados.md) | Contêineres, dados, SAGA e migração | [ADR-003](adr/ADR-003-servicos-e-dados.md) |
| [5. Governança](docs/5-governanca.md) | Identidade, políticas, observabilidade e SLO | [ADR-004](adr/ADR-004-governanca.md) |
| [6. Eventos](docs/6-eventos.md) | Eventos, mensageria, outbox e DLQ | [ADR-005](adr/ADR-005-mensageria.md) |
| [7. Nuvem e implantação](docs/7-nuvem-e-implantacao.md) | Execução, zonas, capacidade e rollout | [ADR-006](adr/ADR-006-nuvem.md) |

Contratos: [openapi.yaml](docs/openapi.yaml) (API de Pedidos) e [pedido-confirmado.yaml](docs/pedido-confirmado.yaml) (evento).

## Provas de conceito

| PoC | O que demonstra | Saída |
|---|---|---|
| [1. API de Pedidos](poc/1-api-de-pedidos/README.md) | Contrato, idempotência, 401, 403, 429 e correlação | [evidencia.md](poc/1-api-de-pedidos/evidencia.md) |
| [2. Fechamento de pedido](poc/2-fechamento-de-pedido/README.md) | SAGA, disjuntor, consumidor idempotente e DLQ | [evidencia.md](poc/2-fechamento-de-pedido/evidencia.md) |
| [3. Implantação](poc/3-implantacao/README.md) | Duas réplicas, rollout undo, função e DLQ | [evidencia.md](poc/3-implantacao/evidencia.md) |

## Os incidentes e onde são tratados

| Incidente | Resposta | Demonstrado em |
|---|---|---|
| Página de produto lenta no pico | Vitrine em projeção separada (partes 4 e 7) | Não demonstrado |
| Clique duplo gerou dois pedidos | `Idempotency-Key` (parte 3) | PoC 1 |
| Venda de item esgotado | Reserva atômica (parte 4) | PoC 2 |
| Transportadora parou a compra | Remessa por evento, após a confirmação (partes 2 e 4) | Não demonstrado |
| App antigo quebrou | Versionamento e `426` (parte 3) | PoC 1 |
| Dois dias para achar a falha | Correlação e traces (parte 5) | PoC 1 (só correlação) |
