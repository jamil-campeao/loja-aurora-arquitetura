# 5. Governança

Cada política abaixo tem um local de aplicação e uma forma de verificar. A decisão está no [ADR-004](../adr/ADR-004-governanca.md). Valores de cota, rotação e amostragem são pontos de partida, a revisar com medições.

## 5.1 Identidade

Um provedor OIDC gerenciado (por exemplo, Amazon Cognito) emite tokens JWT assinados, de curta duração. A loja não guarda senhas.

| Quem | Como obtém o token | Escopos |
|---|---|---|
| Cliente (site e aplicativo) | Login com código de autorização e PKCE | `pedidos:ler`, `pedidos:escrever` |
| Atendimento | Login de funcionário com segundo fator | `pedidos:ler` |
| Marketplace | Credencial de cliente (máquina a máquina) | `pedidos:ler`, `pedidos:escrever` |
| Coletores | Credencial por equipamento, revogável | `coletor:operar` |

O gateway valida assinatura e expiração. A API confere o token de novo e decide permissão e posse do recurso.

A [PoC 1](../poc/1-api-de-pedidos/README.md) usa segredos compartilhados (HS256) gerados localmente. Em produção, a assinatura é assimétrica. **A validar:** se o plugin `jwt` do Kong acompanha a troca de chaves do provedor escolhido sem intervenção manual.

## 5.2 Limite de tráfego

| Alvo | Cota inicial | Onde |
|---|---|---|
| Página de produto (sem login) | 300 por minuto por IP | Gateway |
| Aplicação site e aplicativo, somada | 60 mil por minuto | Gateway |
| Marketplace | 600 por minuto | Gateway |
| Coletores, por equipamento | 120 por minuto | Gateway |
| Finalizações por cliente | 10 por minuto | API |

- A resposta é `429` com `Retry-After`.
- O gateway conhece a aplicação consumidora, não cada cliente. O limite por cliente fica na API.
- Limite por IP pode penalizar muitos clientes atrás do mesmo endereço; o valor precisa ser observado.
- Com a política `local` do Kong, cada instância conta à parte: duas instâncias permitem até o dobro.

## 5.3 mTLS e segredos

| Trecho | Proteção |
|---|---|
| Consumidor → gateway | TLS |
| Gateway → API | mTLS: a API só aceita o certificado do gateway |
| API e worker → PostgreSQL, Redis e broker | TLS e usuário próprio |
| Loja → provedores externos | TLS e credencial do provedor; mTLS se o provedor oferecer |
| Provedores → loja (webhooks) | TLS e assinatura verificada |

- Segredos ficam em um cofre gerenciado e são entregues ao processo na execução.
- Nada de segredo no repositório, na imagem ou no log; o CI procura segredos a cada alteração.
- Troca a cada 90 dias e imediatamente após suspeita de vazamento.
- Certificados são emitidos e renovados automaticamente, com alerta antes do vencimento.

Não há service mesh: com poucos processos, ele custaria mais para operar do que protege.

## 5.4 Local de cada política

| Política | Gateway | Chassi ou API | Domínio |
|---|---|---|---|
| Autenticação | Valida o token | Confere de novo | — |
| Cota por aplicação | Sim | — | — |
| Cota por cliente | — | Sim | — |
| Correlação | Gera | Propaga e registra | — |
| Escopo | — | Sim | — |
| Posse do pedido | — | — | Sim |
| Versão mínima do aplicativo | — | Sim | — |
| Prazo, nova tentativa e disjuntor | — | Sim | Decide o que fazer na falha |
| Estoque e estado do pedido | — | — | Sim |

Regra para escolher: vai para o gateway apenas o que independe do recurso e protege várias entradas.

## 5.5 Gateway e backend for frontend

Há um único gateway (Kong). **Não há BFF**: site e aplicativo usam a mesma API.

Um BFF passa a fazer sentido se as telas do aplicativo exigirem várias chamadas ou formatos diferentes dos do site, a ponto de comprometer o cenário Q1 ou de acoplar as duas evoluções.

## 5.6 Catálogo e versionamento de serviços

| Componente | Time responsável | Contrato | Depende de |
|---|---|---|---|
| Gateway | B (plantão compartilhado) | `kong.yml` | Provedor de identidade, API |
| API | A, B e C, por módulo | [openapi.yaml](openapi.yaml) | PostgreSQL, Redis, pagamento |
| Worker | A, B e C, por módulo | [pedido-confirmado.yaml](pedido-confirmado.yaml), definido na parte 6 | PostgreSQL, broker, transportadora, emissor de nota |

- O catálogo é mantido no repositório e revisado a cada alteração de contrato ou de dono.
- **Artefato:** cada versão é uma imagem identificada pelo commit e implantada pelo digest.
- **API:** `/v1`, `/v2`, com aviso por `Sunset` ([parte 3](3-apis-e-integracoes.md)).
- **Eventos:** versão no nome, como `PedidoConfirmado.v1`.

### Implantação verificável

- Só a esteira implanta; não há cópia manual para servidores.
- Todas as réplicas usam o mesmo digest, e um alerta dispara se houver versões diferentes fora de um rollout.
- Cada *feature flag* tem nome único, dono e data de remoção, e nunca é reaproveitada.
- Há uma chave de desligamento para a finalização de compra, testada periodicamente.
- Toda implantação tem revisão de uma segunda pessoa e procedimento de retorno.

## 5.7 Logs e métricas

A instrumentação usa OpenTelemetry, e o armazenamento e a consulta ficam em um serviço gerenciado.

**Log estruturado**, com: horário, nível, processo, versão, `correlacaoId`, `traceId`, `pedidoId`, operação, resultado e duração. Não registra nome, endereço, contato nem token.

| Métrica | O que revela |
|---|---|
| Taxa, erros e duração por rota | Saúde da API (Q1) |
| Pedidos confirmados e recusados por minuto | Saúde do negócio |
| SAGAs em `requer_intervencao` | Trabalho que exige uma pessoa |
| Idade do item mais antigo no outbox | Publicação parada |
| Atraso dos consumidores e tamanho das DLQs | Reações paradas |
| Idade da projeção da vitrine | Limite de 30 s (Q2) |
| Estado dos disjuntores | Falha de dependência |

Identificadores de cliente e de pedido não são rótulos de métrica, por cardinalidade e por privacidade.

## 5.8 Traces e SLO

Os traces usam o padrão W3C `traceparent`, propagado da requisição para o outbox e para os consumidores. Guardam-se todos os traces com erro e 10% dos demais.

**Como responder ao incidente I6:** a partir do número do pedido, encontrar o `correlacaoId` no log e abrir o trace, que mostra em que passo e em qual sistema houve a falha.

| Item | Definição |
|---|---|
| Indicador | Proporção de `POST /v1/pedidos` sem erro 5xx e respondidos em até 2 s. Recusas de negócio contam como sucesso |
| Objetivo | 99,9% por mês |
| Orçamento de erro | Cerca de 43 minutos em um mês de 30 dias |
| Alerta | Quando o ritmo de consumo do orçamento for esgotá-lo antes do fim do mês |
| Orçamento esgotado | Só correções são implantadas até recuperar |

Um 202 conta como resposta aceita, por isso há um segundo indicador: proporção de pedidos em `em_processamento` resolvidos em até 15 minutos.

A parada de 40 minutos causada pela transportadora (I4) teria consumido quase todo o orçamento de um mês.
