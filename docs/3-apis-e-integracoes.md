# 3. APIs e integrações

## 3.1 Consumidores e tipos de API

| Consumidor | Necessidade | Tipo de API | Como se identifica |
|---|---|---|---|
| Site e aplicativo | Navegar, comprar, acompanhar | Pública para clientes da loja | Token do cliente |
| Marketplace parceiro | Publicar catálogo e criar pedidos | De parceiro | Credencial do parceiro, com cota própria |
| Atendimento | Consultar pedidos de clientes | Interna | Token do funcionário, com escopo de leitura |
| Coletores do centro de distribuição | Separar e expedir, mesmo com rede instável | Interna, em lote | Credencial do equipamento |
| Provedor de pagamento e transportadora | Avisar mudanças de estado | Webhook recebido pela loja | Assinatura da mensagem |

## 3.2 Estilo: REST com OpenAPI

As APIs usam recursos HTTP com JSON e contrato OpenAPI. A decisão está no [ADR-002](../adr/ADR-002-estilo-de-api.md).

| Estilo | Onde ajudaria | Por que não foi escolhido |
|---|---|---|
| gRPC | Comandos internos tipados | Os módulos do monólito se chamam em processo; para navegador e parceiro, exige mais adaptação |
| GraphQL | Telas com seleção variável de campos | Segundo estilo a operar, com custo de autorização por campo e consultas N+1 |
| WebSocket | Atualização em tempo real | Exige tratar reconexão e ordem; consultar o pedido com `Retry-After` basta hoje |

## 3.3 API de Pedidos

O contrato completo está em [openapi.yaml](openapi.yaml).

| Operação | Uso |
|---|---|
| `POST /v1/pedidos` | Finalizar compra |
| `GET /v1/pedidos` | Listar, com paginação por cursor |
| `GET /v1/pedidos/{pedidoId}` | Consultar um pedido |

### Finalizar compra

```mermaid
sequenceDiagram
    participant C as Cliente
    participant A as API de Pedidos
    participant E as Estoque
    participant P as Pagamento

    C->>A: POST /v1/pedidos (Idempotency-Key)
    A->>E: reservar
    A->>P: autorizar
    alt concluído no prazo
        A-->>C: 201 pedido confirmado
    else pagamento sem resposta no prazo
        A-->>C: 202 + Location
        C->>A: GET /v1/pedidos/{id}
        A-->>C: 200 estado atual
    end
```

Um resultado desconhecido não é tratado como recusa: o pedido fica `em_processamento` até o provedor responder ou ser consultado. O prazo é definido na parte 4.

### Clique duplo (I2)

- O cliente gera uma `Idempotency-Key` por intenção de compra e a repete em toda nova tentativa.
- A chave vale por 24 horas, no escopo do consumidor.
- Mesma chave e mesmo corpo: mesmo pedido, sem nova reserva nem autorização.
- Mesma chave com corpo diferente: `422 chave_idempotencia_reutilizada`.
- Mesma chave enquanto a primeira ainda é processada: `409 requisicao_em_andamento`.
- A mesma chave é repassada ao provedor de pagamento, se ele a suportar (a confirmar).

Isso não protege o caso em que o cliente gera **duas chaves diferentes** para a mesma compra. O site e o aplicativo precisam guardar a chave até receber uma resposta.

## 3.4 Mapa de erros

O corpo de erro da API é `ErroAPI` (`codigo`, `mensagem`, `detalhes`, `correlacaoId`). Os erros emitidos pelo gateway (401 e 429) trazem apenas `message`.

| HTTP | `codigo` | Quando | O que o cliente faz |
|---|---|---|---|
| 400 | `requisicao_invalida` | Corpo ou parâmetro fora do contrato | Corrige; não repete |
| 401 | (gateway) | Sem credencial válida | Autentica novamente |
| 403 | `sem_permissao` | Credencial sem o escopo | Não repete |
| 404 | `pedido_nao_encontrado` | Pedido inexistente ou de outro cliente | Não repete |
| 409 | `estoque_insuficiente` | Item esgotado na reserva | Ajusta o carrinho |
| 409 | `requisicao_em_andamento` | Mesma chave ainda em processamento | Aguarda e repete com a mesma chave |
| 422 | `pagamento_recusado` | Provedor recusou | Troca o meio de pagamento, com nova chave |
| 422 | `chave_idempotencia_reutilizada` | Chave usada com outro corpo | Gera nova chave |
| 426 | `atualizacao_obrigatoria` | Aplicativo abaixo da versão mínima | Mostra a tela de atualização |
| 429 | (gateway) | Cota esgotada | Espera o `Retry-After` |
| 503 | `dependencia_indisponivel` | Não foi possível reservar ou iniciar o pagamento | Repete depois, com a mesma chave |

Nenhuma mensagem de erro expõe dado pessoal ou detalhe interno.

## 3.5 Evolução do contrato (I5)

| Mudança | Exemplo | Tratamento |
|---|---|---|
| Aditiva | Novo campo opcional, nova operação | Permanece em `/v1` |
| Incompatível | Renomear ou remover campo, tornar obrigatório, mudar unidade | Nova versão `/v2` |

- Clientes ignoram campos desconhecidos e tratam um `estado` novo como `em_processamento`.
- **Aplicativo:** envia `X-App-Version`. Ao retirar `/v1`, a versão mínima sobe e as anteriores recebem `426` ([cenário Q3](1-contexto-e-qualidade.md)).
- **Marketplace:** `/v1` permanece por 90 dias após o aviso, com o cabeçalho `Sunset` informando a data (RFC 8594).
- **Site:** é publicado junto com o backend, mas páginas abertas no navegador seguem em `/v1` até serem recarregadas.
- **CI:** teste de contrato e comparação do `openapi.yaml` com a versão anterior reprovam mudança incompatível dentro da mesma versão.

## 3.6 Adaptadores de integração

As regras de pedido conhecem apenas as interfaces da loja. Cada adaptador traduz o vocabulário e o protocolo do terceiro.

```mermaid
flowchart LR
    pedidos["Pedidos"] --> portaPag["PortaPagamento"] --> adaptPag["Adaptador do provedor"] --> prov["Provedor de pagamento"]
    entrega["Entrega"] --> portaTr["PortaTransportadora"] --> adaptTr["Adaptador da transportadora"] --> transp["Transportadora"]
```

| Interface | Operações | Resultados |
|---|---|---|
| `PortaPagamento` | `autorizar`, `cancelar`, `consultar` | autorizado, recusado, indeterminado |
| `PortaTransportadora` | `solicitar_remessa`, `consultar` | aceita, rejeitada, indisponível |

- **Pagamento:** o site e o aplicativo trocam os dados do meio de pagamento por um token diretamente com o provedor. O backend recebe só o token.
- **Transportadora:** a remessa é solicitada depois da confirmação, a partir do evento `PedidoConfirmado`. O frete exibido na compra vem de uma tabela da própria loja, não de cotação em tempo real (premissa a validar), para que a queda da transportadora não pare a venda (I4).
- **Webhooks:** a loja verifica a assinatura, registra o identificador do aviso e ignora repetições.

## 3.7 Coletores do centro de distribuição

- `GET /v1/coletor/tarefas` entrega a lista de separação.
- `POST /v1/coletor/leituras` recebe um lote; cada leitura tem um identificador próprio.
- Sem rede, o coletor guarda as leituras e envia depois. O servidor ignora identificadores já processados e responde o resultado de cada item.
- **Limite:** enquanto o coletor está sem rede, o sistema não vê a separação feita.

Essas rotas não fazem parte do `openapi.yaml`, que cobre a API de Pedidos.

## 3.8 Plataforma de APIs

| Dimensão | Decisão |
|---|---|
| Desenvolvimento | Contrato versionado no repositório, revisado antes do código e verificado no CI |
| Execução | Kong em modo sem banco (DB-less), com a configuração em `kong.yml` versionado: rota, autenticação, cota por consumidor e identificador de correlação |
| Engajamento | Documentação gerada do contrato, registro de mudanças e um contato por parceiro para avisos de descontinuação |

O gateway cuida apenas do que não depende do recurso. Regras de pedido, como dono do pedido e disponibilidade, ficam na aplicação. Políticas e limites são detalhados na parte 5.
