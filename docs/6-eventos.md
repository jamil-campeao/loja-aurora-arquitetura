# 6. Eventos

A decisão está no [ADR-005](../adr/ADR-005-mensageria.md). Evento é um fato que já ocorreu; quem publica não sabe quem vai reagir.

## 6.1 Quando usar evento

Usa-se evento quando a origem **não precisa da resposta** para concluir. Reservar estoque e autorizar pagamento decidem se o pedido existe, por isso são chamadas diretas, orquestradas pela SAGA ([parte 4](4-servicos-e-dados.md)). Emitir nota, solicitar entrega e avisar o cliente reagem ao pedido já confirmado.

## 6.2 Eventos do pedido

| Evento | Quando ocorre | Publica | Consome |
|---|---|---|---|
| `PedidoConfirmado.v1` | Estoque reservado e pagamento autorizado | Pedidos | Nota fiscal, Entrega, Notificações |
| `PedidoRecusado.v1` | Recusa definitiva | Pedidos | Notificações |
| `NotaFiscalEmitida.v1` | Nota autorizada | Nota fiscal | Notificações |
| `RemessaDespachada.v1` | Transportadora recebe o volume | Entrega | Notificações |
| `SaldoAlterado.v1` | Saldo de um item muda | Estoque | Catálogo (projeção da vitrine) |
| `ProdutoAtualizado.v1` | Cadastro ou preço muda | Catálogo | Catálogo (projeção da vitrine) |

## 6.3 Contrato de PedidoConfirmado.v1

O contrato está em [pedido-confirmado.yaml](pedido-confirmado.yaml).

- O envelope leva `eventoId`, `tipo`, `ocorridoEm`, `produtor`, `correlacaoId` e, se houver, `traceparent`.
- Os dados são mínimos: identificador do pedido, itens e total.
- **Nome e endereço não viajam no evento.** Entrega, Nota fiscal e Notificações os consultam na interface pública de Pedidos. Assim o dado pessoal não fica em filas nem em DLQs (LGPD).
- **Custo aceito:** os consumidores dependem de o módulo Pedidos estar disponível para concluir o trabalho. Se não estiver, a mensagem é tentada de novo.

## 6.4 Broker: RabbitMQ gerenciado

```mermaid
flowchart LR
    pedidos["Pedidos<br/>outbox"] -->|publicador| troca{{"exchange de tópico<br/>loja.eventos"}}
    troca -->|pedido.confirmado.v1| filaNota["fila nota-fiscal"] --> nota["Nota fiscal"]
    troca --> filaEntrega["fila entrega"] --> entrega["Entrega"]
    troca --> filaNotif["fila notificacoes"] --> notif["Notificações"]
    filaNota -. falha definitiva .-> dlqNota["DLQ nota-fiscal"]
    filaEntrega -. falha definitiva .-> dlqEntrega["DLQ entrega"]
    filaNotif -. falha definitiva .-> dlqNotif["DLQ notificacoes"]
```

| Modelo | Comportamento | Uso aqui |
|---|---|---|
| Fila | Cada mensagem vai a um dos consumidores e sai após a confirmação | Uma por módulo consumidor |
| Tópico | Copia a publicação para cada fila inscrita | A exchange `loja.eventos` |
| Log | Retém os registros e permite releitura | Não adotado |

- Filas replicadas (*quorum*), mensagens persistentes, confirmação do publicador e `ack` manual do consumidor, só depois do efeito gravado.

### Partição, ordem e grupos de consumidores

- O RabbitMQ não usa partições. O papel de um **grupo de consumidores** é feito pela fila: várias instâncias do mesmo módulo leem a mesma fila e dividem as mensagens. Módulos diferentes têm filas diferentes e cada um recebe sua cópia.
- **A ordem não é garantida**, porque há consumidores concorrentes e novas tentativas. Os consumidores de `PedidoConfirmado.v1` tratam cada pedido isoladamente e não dependem dela.
- Na vitrine a ordem importa: cada evento de saldo ou produto leva um número de versão do item, e uma versão antiga é ignorada.
- Se algum consumidor passar a exigir ordem por pedido, a chave seria o `pedidoId`, com um consumidor ativo por fila ou uma exchange de hash consistente. Com um log como o Kafka, `pedidoId` seria a chave de partição.

## 6.5 Outbox, inbox e idempotência

```mermaid
sequenceDiagram
    participant P as Pedidos
    participant B as Banco
    participant R as Publicador (worker)
    participant Q as RabbitMQ
    participant C as Consumidor

    P->>B: confirma pedido e grava evento no outbox (mesma transação)
    R->>B: lê eventos pendentes
    R->>Q: publica
    Q-->>R: confirmação
    R->>B: marca como publicado
    Q->>C: entrega
    C->>B: registra eventoId no inbox e grava o efeito (mesma transação)
    C-->>Q: ack
```

- **Outbox:** evita que o pedido seja confirmado e o evento se perca, ou o contrário. Se o publicador cair entre publicar e marcar, o evento é publicado de novo.
- **Inbox:** cada consumidor tem uma chave única `(consumidor, eventoId)`. Repetição encontrada no inbox é confirmada sem novo efeito.
- A entrega é **pelo menos uma vez**; o objetivo é **efeito único**. Não há entrega exatamente uma vez que atravesse banco, broker e sistemas externos.
- **Efeito fora do banco:** a emissão da nota chama um terceiro. O `pedidoId` é enviado como chave de idempotência; se o emissor não a suportar, consulta-se antes de emitir. Entre a emissão e a gravação ainda há uma janela em que uma queda exige conferência.

## 6.6 Novas tentativas e DLQ

| Tipo de falha | Exemplo | Tratamento |
|---|---|---|
| Temporária | Emissor fora do ar | 5 tentativas, com esperas de 10 s, 30 s, 2 min e 10 min; depois DLQ |
| Permanente | Mensagem fora do contrato | Direto para a DLQ, sem nenhum efeito |

A espera é feita em filas de atraso com tempo de vida, que devolvem a mensagem à fila do consumidor.

A DLQ só funciona com responsável:

- **Dono:** o time do módulo consumidor.
- **Alerta:** qualquer mensagem na DLQ.
- **Procedimento:** ler a causa registrada, corrigir o defeito ou o dado, republicar com o mesmo `eventoId` e conferir o efeito.
- **Retenção:** 14 dias, valor inicial.

## 6.7 Evolução e observação

- Campo opcional novo mantém a `v1`; mudança incompatível cria `v2`, publicada em paralelo até o último consumidor migrar.
- O CI valida o exemplo do contrato e compara o esquema com a versão anterior.
- Medem-se a idade do outbox, o tamanho e a idade das filas e as mensagens nas DLQs ([parte 5](5-governanca.md)).
- Enquanto a nota ou a remessa não chegam, o cliente vê o pedido confirmado com esses itens como pendentes.
