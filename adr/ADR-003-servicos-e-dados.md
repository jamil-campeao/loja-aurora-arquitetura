# ADR-003 — Executar o monólito como API e worker sobre um PostgreSQL com um esquema por módulo

- **Estado:** aceita
- **Data:** 2026-12-30

## Contexto

O [ADR-001](ADR-001-estilo-inicial.md) definiu um monólito modular. Falta decidir como ele executa, onde ficam os dados e como sair da aplicação atual. Três incidentes pesam aqui: busca, carrinho e pedido disputando o mesmo banco (I1), itens vendidos sem estoque (I3) e compra parada pela transportadora (I4).

Este registro **complementa** o ADR-001, sem substituí-lo: continua havendo um código e um artefato, executado agora como dois tipos de processo.

## Forças

- Nenhum pedido confirmado sem reserva (Q2).
- Página de produto com p95 ≤ 800 ms durante 240 pedidos por minuto (Q1).
- Falha de um serviço externo não pode parar a venda.
- Três times sem especialistas em infraestrutura.
- Cada dado com um único dono.

## Alternativas

| Decisão | Alternativa | Atende | Custo ou risco |
|---|---|---|---|
| Execução | Um processo só | Menor operação | Trabalho lento disputa recursos com a compra |
| Execução | **API e worker** | Isola o trabalho que pode esperar | Dois processos a implantar e observar |
| Execução | Vitrine como serviço separado | Isola a navegação e escala à parte | Nova esteira, sincronização e falha parcial |
| Dados | **Um PostgreSQL, um esquema por módulo** | Transação local na reserva, uma operação | Banco é ponto comum de falha e de carga |
| Dados | Um banco por módulo | Isolamento | Oito bancos e consistência distribuída |
| Dados | Persistência poliglota | Modelo adequado ao catálogo | Duas tecnologias de armazenamento principais |
| Vitrine | **Projeção em Redis** | Tira a leitura do banco | Cópia defasada e componente extra |
| Vitrine | Réplica de leitura | Simples | Menos folga para o pico de leitura |
| Vitrine | Motor de busca | Busca melhor | Operação bem mais cara |

### Comparação pelas mesmas forças

**Sim**: atende. **Parte**: atende com ressalva. **Não**: não atende. A avaliação é qualitativa, sem medição.

**Execução**

| Alternativa | Reserva (Q2) | Vitrine no pico (Q1) | Falha externa | Operação | Dono único |
|---|---|---|---|---|---|
| Um processo só | Sim | Parte | Parte | Sim | Sim |
| **API e worker** | Sim | Parte | Sim | Parte | Sim |
| Vitrine como serviço | Sim | Sim | Sim | Não | Sim |

**Dados**

| Alternativa | Reserva (Q2) | Vitrine no pico (Q1) | Operação | Dono único |
|---|---|---|---|---|
| **Um PostgreSQL, um esquema por módulo** | Sim | Não | Sim | Sim |
| Um banco por módulo | Parte | Parte | Não | Sim |
| Persistência poliglota | Sim | Parte | Não | Sim |

**Vitrine**

| Alternativa | Vitrine no pico (Q1) | Operação |
|---|---|---|
| **Projeção em Redis** | Sim | Parte |
| Réplica de leitura | Parte | Sim |
| Motor de busca | Sim | Não |

**O que decide:** a escolha é do conjunto. O banco único não atende sozinho o pico da vitrine; quem atende é a projeção. **Custo aceito:** mais componentes e o banco como ponto comum de falha.

## Decisão

- Executar o artefato como **API** e **worker**.
- Usar **um PostgreSQL**, com esquema e usuário por módulo.
- Aplicar **CQRS apenas à vitrine**, com projeção em Redis e defasagem máxima de 30 s.
- Orquestrar o fechamento com **SAGA** no módulo Pedidos.
- Migrar com o **padrão estrangulador**, começando por catálogo e vitrine.

### O que o caso Netflix acrescenta

Em 2008, a corrupção do banco relacional central da Netflix interrompeu o envio de DVDs por três dias. A empresa migrou para a nuvem até janeiro de 2016, reescrevendo quase todo o sistema, trocando o banco central por bancos NoSQL e dividindo o monólito.

O caso pesa **contra** a escolha de um único banco: ele é um ponto comum de falha. A Loja Aurora aceita esse risco porque tem uma equipe pequena e uma escala muito menor, e porque o incidente a resolver é de disputa de leitura, tratada pela projeção. A mitigação da queda do banco, com cópia em outra zona, é decidida na parte 7.

O caso também mostra que reescrever leva anos. Por isso a migração é por partes e reversível, e o que se copia é o método de reduzir dependências medidas, não as ferramentas da Netflix.

## Consequências

**Positivas**

- A reserva de estoque é uma transação local.
- A indisponibilidade da transportadora deixa a remessa pendente sem impedir a venda.
- A vitrine deixa de consultar o banco no caminho normal.

**Negativas**

- A queda do PostgreSQL interrompe a compra.
- O cliente pode ver como disponível um item que acabou nos últimos 30 s.
- Há mais componentes a operar: worker, Redis e broker.
- Durante a migração, dois sistemas precisam ser conferidos.

**Riscos aceitos**

- A SAGA pode terminar em `requer_intervencao` e depender de uma pessoa.
- Prazos e limites de disjuntor são estimativas ainda não medidas.

## Evidências

- [Parte 4](../docs/4-servicos-e-dados.md).
- [PoC 1](../poc/1-api-de-pedidos/evidencia.md): recusa de pagamento libera a reserva. Usa dados em memória, portanto não demonstra o PostgreSQL.
- [PoC 2](../poc/2-fechamento-de-pedido/evidencia.md): compensação, disjuntor aberto, `requer_intervencao` e disputa pela última unidade. Usa SQLite e não tem worker que retome SAGAs.
- Previsto: teste de carga da vitrine durante o fechamento de pedidos.

## Revisão

Reavaliar se a carga do banco passar de 70% de CPU no pico, se o teste de carga não atingir o Q1, se a defasagem da vitrine passar de 30 s com frequência ou se um módulo precisar escalar ou ser implantado sozinho.
