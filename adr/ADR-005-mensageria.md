# ADR-005 — Publicar eventos por outbox em RabbitMQ, com uma fila e uma DLQ por consumidor

- **Estado:** aceita
- **Data:** 2026-12-30

## Contexto

Depois de confirmado o pedido, três módulos reagem: Nota fiscal, Entrega e Notificações. Dependências externas não podem parar a venda (I4) e um pedido não pode gerar efeito duplicado (I2). O volume é de 3 mil pedidos por dia, e o projeto dimensiona para 240 por minuto. O fechamento em si é uma SAGA orquestrada ([ADR-003](ADR-003-servicos-e-dados.md)); este registro trata das reações.

## Forças

- Nenhum evento perdido quando o pedido é confirmado.
- Efeito único apesar de reentregas.
- Falha de um consumidor não afeta os outros.
- Pouca operação para a equipe.
- Dado pessoal fora das filas.
- **Portabilidade:** o mesmo broker em produção e no ambiente local, sem depender de um provedor.

## Alternativas

| Alternativa | Atende | Custo ou risco |
|---|---|---|
| Chamada direta após confirmar | Simples, sem componente novo | Acopla a venda à disponibilidade dos consumidores e perde o efeito se o processo cair |
| Só o outbox, lido pelos módulos no banco | Sem broker no monólito | Consumidores disputam o banco e reimplementam nova tentativa e DLQ |
| **RabbitMQ gerenciado** | Cópia por consumidor, DLQ e roteamento | Sem releitura do histórico |
| Kafka gerenciado | Retenção, releitura e ordem por partição | Custo e complexidade sem uso para a releitura neste volume |
| SNS com SQS | Totalmente gerenciado, com DLQ | Maior dependência do provedor, sem releitura |

### Comparação pelas mesmas forças

**Sim**: atende. **Parte**: atende com ressalva. **Não**: não atende. A avaliação é qualitativa, sem medição.

| Alternativa | Sem perda | Efeito único | Isolamento entre consumidores | Operação | Dado pessoal | Portabilidade |
|---|---|---|---|---|---|---|
| Chamada direta | Não | Não | Não | Sim | Sim | Sim |
| Outbox lido no banco | Sim | Parte | Parte | Parte | Sim | Sim |
| **RabbitMQ** | Sim | Sim | Sim | Parte | Sim | Sim |
| Kafka | Sim | Sim | Sim | Não | Sim | Sim |
| SNS com SQS | Sim | Sim | Sim | Sim | Sim | Não |

**O que decide:** SNS com SQS é melhor em operação. O RabbitMQ foi escolhido pela portabilidade. **Custo aceito:** administrar filas, filas de espera e DLQs em um broker, ainda que gerenciado. Se a portabilidade perder importância, SNS com SQS é a primeira alternativa a reavaliar.

## Decisão

- **RabbitMQ gerenciado**, com exchange de tópico e uma fila e uma DLQ por consumidor.
- **Outbox** em quem publica e **inbox** em quem consome.
- Evento com **dados mínimos**; dados pessoais são consultados no módulo Pedidos.
- **5 tentativas** com espera crescente para falhas temporárias; mensagem inválida vai direto à DLQ.

### O que o caso LinkedIn acrescenta

O LinkedIn começou como um monólito Java, decompôs em serviços síncronos e viu a cadeia de chamadas ter disponibilidade pior que a de cada serviço. Criou o Kafka, apresentado em 2011, um log em que ler não consome a mensagem, porque muitos consumidores precisavam dos mesmos dados, em grande volume. Na época eram quase um bilhão de mensagens por dia.

Daí vêm duas conclusões:

1. **Reações que não precisam de resposta não devem ficar na cadeia síncrona.** Por isso nota, entrega e notificação reagem a um evento.
2. **A ferramenta segue o problema.** A Loja Aurora tem três consumidores e alguns milhares de pedidos por dia. O próprio curso ressalta que o caso não justifica trocar uma integração simples que funciona. Um log distribuído não se paga aqui.

## Consequências

**Positivas**

- A indisponibilidade de um consumidor acumula mensagens sem afetar a compra.
- Cada consumidor falha, repete e é corrigido por conta própria.

**Negativas**

- Consistência eventual: nota e remessa aparecem depois da confirmação.
- Um consumidor novo não relê eventos antigos.
- Ordem não garantida.
- Broker, filas de atraso e DLQs passam a ser operados e observados.
- Consumidores dependem da interface de Pedidos para obter o dado pessoal.

**Riscos aceitos**

- Se o emissor de nota não suportar idempotência, resta uma janela de possível duplicidade.

## Evidências

- [Parte 6](../docs/6-eventos.md) e [contrato](../docs/pedido-confirmado.yaml).
- [PoC 2](../poc/2-fechamento-de-pedido/evidencia.md): mensagem repetida com uma só nota, mensagem inválida na DLQ e novas tentativas. A [PoC 3](../poc/3-implantacao/evidencia.md) exercita a DLQ em funções, com outra tecnologia.

## Revisão

Reavaliar se surgir a necessidade de reprocessar o histórico, se o número de consumidores e de fluxos de dados crescer de forma que as cópias por fila fiquem caras de manter, ou se o volume se aproximar do limite medido do broker.
