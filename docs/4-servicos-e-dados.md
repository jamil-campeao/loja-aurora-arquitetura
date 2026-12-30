# 4. Serviços e dados

As decisões estão no [ADR-003](../adr/ADR-003-servicos-e-dados.md) e partem do monólito modular do [ADR-001](../adr/ADR-001-estilo-inicial.md).

## 4.1 Bounded contexts

Cada módulo é um contexto com vocabulário próprio. A mesma palavra muda de sentido entre eles.

| Contexto | "Produto" ou "item" significa |
|---|---|
| Catálogo | Descrição, fotos e preço vigente |
| Carrinho | Intenção de compra, sem garantia de preço ou estoque |
| Pedidos | Item comprado, com o preço congelado no fechamento |
| Estoque | Saldo físico e reservas de um código |
| Entrega | Volume a transportar |
| Nota fiscal | Linha com classificação fiscal e valor |

Pagamentos fala em **autorização** e Notificações em **mensagem**; nenhum dos dois precisa conhecer o produto.

## 4.2 Diagrama de contêineres

Um mesmo artefato é executado como dois processos: a **API**, que atende requisições, e o **worker**, que faz o trabalho que pode esperar.

```mermaid
flowchart TB
    consumidores["Site, aplicativo, marketplace,<br/>atendimento e coletores"]

    subgraph loja["Backend da Loja Aurora"]
        kong["Gateway<br/>Kong"]
        api["API<br/>monólito modular"]
        worker["Worker<br/>mesmo código"]
        banco[("PostgreSQL<br/>um esquema por módulo")]
        cache[("Redis<br/>projeção da vitrine")]
        broker["Broker<br/>(definido na parte 6)"]
    end

    pag["Provedor de pagamento"]
    transp["Transportadora"]
    nf["Emissor de nota fiscal"]

    consumidores --> kong --> api
    api --> banco
    api --> cache
    api --> pag
    banco -. outbox .-> worker
    worker --> broker
    broker --> worker
    worker --> banco
    worker --> cache
    worker --> pag
    worker --> transp
    worker --> nf
```

| Contêiner | Responsabilidade |
|---|---|
| Gateway | Correlação, identidade e cota |
| API | Requisições de clientes, fechamento do pedido e leitura da vitrine |
| Worker | Publicação dos eventos, reações ao pedido confirmado, retomada de SAGAs pendentes e importação do catálogo |

## 4.3 Dono de cada dado e persistência

Há um PostgreSQL com **um esquema e um usuário de banco por módulo**. O usuário de um módulo não tem permissão nos esquemas dos outros, o que faz o banco cobrar a regra de propriedade.

| Dado | Dono (único que escreve) | Persistência | Dado pessoal |
|---|---|---|---|
| Produtos e preços | Catálogo | PostgreSQL | Não |
| Projeção da vitrine | Catálogo | Redis (pode ser reconstruída) | Não |
| Carrinhos | Carrinho | PostgreSQL | Vinculado ao cliente |
| Pedidos, estados e SAGA | Pedidos | PostgreSQL | Sim: cliente e endereço |
| Autorizações | Pagamentos | PostgreSQL | Referência do provedor; nenhum dado do meio de pagamento |
| Saldo e reservas | Estoque | PostgreSQL | Não |
| Remessas | Entrega | PostgreSQL | Sim: endereço |
| Notas emitidas | Nota fiscal | PostgreSQL | Sim |
| Envios | Notificações | PostgreSQL | Sim: contato |

**LGPD:** cada módulo guarda só o dado pessoal que usa; logs não registram nome, endereço nem contato. Os prazos de retenção e o procedimento de exclusão ainda precisam ser definidos com o responsável pelos dados.

Um módulo não faz `JOIN` nas tabelas de outro. O que precisa de outro módulo é pedido pela interface pública ou copiado a partir de um evento.

## 4.4 SAGA do fechamento de pedido

O pagamento está fora da loja, então não existe transação única que cubra estoque e pagamento. O módulo Pedidos **orquestra** os passos e registra o andamento a cada um.

| Passo | Ação | Compensação |
|---|---|---|
| 1 | Criar o pedido `em_processamento` | Marcar como `recusado` |
| 2 | Reservar estoque | Liberar a reserva |
| 3 | Autorizar o pagamento | Cancelar a autorização |
| 4 | Confirmar o pedido e gravar `PedidoConfirmado.v1` no outbox, na mesma transação | — |

```mermaid
stateDiagram-v2
    [*] --> em_processamento
    em_processamento --> confirmado: reserva e autorização
    em_processamento --> compensando: recusa ou prazo esgotado
    compensando --> recusado: compensações concluídas
    compensando --> requer_intervencao: compensação falhou após as tentativas
    requer_intervencao --> recusado: resolvido por uma pessoa
```

- **Reserva sem sobra (Q2):** a baixa é uma atualização condicional e atômica, `UPDATE ... SET disponivel = disponivel - qtd WHERE sku = ? AND disponivel >= qtd`. Se nenhuma linha muda, não há estoque.
- **Resultado desconhecido:** se o provedor não responde no prazo, o pedido fica `em_processamento`, a API devolve 202 e o worker **consulta** o provedor antes de qualquer nova autorização.
- **Limite da espera:** sem resposta em 15 minutos, a SAGA cancela a autorização e libera a reserva. O prazo é uma premissa a ajustar com o provedor.
- **Queda no meio:** o worker retoma as SAGAs paradas a partir do passo registrado. Por isso cada passo e cada compensação precisam ser idempotentes.
- **`requer_intervencao`:** gera alerta e tem um responsável. Para o cliente, o pedido continua `em_processamento`.

A SAGA não isola os passos como uma transação: outro cliente vê o estoque reservado mesmo que a compra seja desfeita depois.

## 4.5 Prazo, nova tentativa e disjuntor

Os valores são pontos de partida, a calibrar com medições.

| Chamada | Prazo | Nova tentativa | Disjuntor | Se falhar |
|---|---|---|---|---|
| Autorizar pagamento (na requisição) | 1,5 s | Nenhuma na requisição | Abre após 5 falhas seguidas; testa de novo após 30 s | Sem resposta: 202. Disjuntor aberto: 503 |
| Consultar ou cancelar pagamento (worker) | 3 s | 5, com espera exponencial e variação aleatória | O mesmo do provedor | `requer_intervencao` |
| Solicitar remessa | 3 s | 5, com espera exponencial | Abre após 5 falhas; 60 s | Remessa fica pendente; a mensagem vai para a DLQ e é reprocessada. A venda continua (I4) |
| Emitir nota fiscal | 5 s | 5, com espera exponencial | Abre após 5 falhas; 60 s | Mensagem vai para a DLQ |

- Só se repete operação idempotente ou protegida por chave.
- Erro de negócio (pagamento recusado) não é repetido nem conta como falha para o disjuntor.
- O prazo de 1,5 s deixa folga para a meta de 2 s do cenário Q1.

## 4.6 CAP, CQRS e event sourcing

**CAP** é a escolha feita quando há partição de rede, e ela difere por operação:

| Operação | Durante uma falha de comunicação | Escolha |
|---|---|---|
| Reservar estoque | Sem acesso ao banco, a compra é recusada | Consistência |
| Ver a vitrine | Mostra a última cópia disponível | Disponibilidade |

**CQRS, só na vitrine:** a escrita continua no PostgreSQL; a leitura da página de produto usa uma projeção no Redis, atualizada por eventos, com defasagem de até 30 s.

- A disponibilidade exibida é informativa. Quem decide é a reserva.
- A idade da projeção é medida e gera alerta acima de 30 s.
- Se o Redis cair, a API lê o PostgreSQL com um limite de consultas simultâneas, para não voltar a disputar o banco com o pedido (I1).

**Event sourcing: não adotado.** Nada exige reconstruir o estado a partir de eventos. A auditoria é atendida por uma tabela com o histórico de mudanças de estado do pedido.

## 4.7 Migração com o padrão estrangulador

O gateway entra primeiro na frente da aplicação atual, e as rotas passam para o novo backend uma parte de cada vez.

| Fase | O que muda | Como voltar |
|---|---|---|
| 0 | Gateway na frente da aplicação atual; chassi do novo backend pronto | Retirar o gateway do caminho |
| 1 | Catálogo e vitrine | Apontar a rota de volta |
| 2 | Entrega | Apontar de volta; remessas pendentes são conferidas |
| 3 | Pedidos, pagamentos e estoque, juntos | Exige reconciliar os pedidos criados no novo |
| 4 | Carrinho, nota fiscal e notificações; desligamento da aplicação antiga | Por módulo |

- **Um só escritor em cada momento:** na fase 1, o cadastro continua no sistema atual, e o novo recebe cópias. A escrita passa para o novo em um segundo passo, depois de comparar os dois.
- **Estoque:** permanece no sistema atual até a fase 3.
- **Risco:** os dois sistemas podem divergir. Uma conferência diária compara produtos e, depois, pedidos.
- Nenhuma virada é feita perto da Black Friday.

### Chassi

Código comum que todo processo usa: configuração por ambiente, log estruturado com correlação, verificações de saúde, métricas e a política de prazo, nova tentativa e disjuntor. Assim essas regras não são reescritas em cada módulo.
