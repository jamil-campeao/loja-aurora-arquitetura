# 7. Nuvem e implantação

A decisão está no [ADR-006](../adr/ADR-006-nuvem.md). Este é o desenho proposto: nada foi provisionado em nuvem, e a [PoC 3](../poc/3-implantacao/) o demonstra localmente.

## 7.1 Modelo de execução

Provedor: AWS, com Kubernetes gerenciado (EKS).

| Componente | Execução | Motivo |
|---|---|---|
| Gateway (Kong) | Pods no EKS, ao menos 2 | Não pode ser ponto único |
| API | Pods no EKS, com escala automática | Carga contínua com picos |
| Worker | Pods no EKS | Consome filas sem parar |
| Miniaturas do catálogo | Função (Lambda) disparada por imagem nova | Carga em rajada e ociosa no resto do tempo |
| PostgreSQL | Serviço gerenciado (RDS), com réplica em outra zona | A equipe não opera banco |
| Redis | Gerenciado (ElastiCache), com réplica | Projeção da vitrine |
| RabbitMQ | Gerenciado (Amazon MQ), em cluster | Parte 6 |
| Identidade | Cognito | Parte 5 |
| Segredos e configuração | Secrets Manager e Parameter Store | Fora da imagem |
| Imagens e arquivos | S3 | Estado fora das réplicas |

A função não guarda estado: lê a imagem do S3, grava a miniatura no S3 e, se falhar repetidamente, o evento vai para uma DLQ.

## 7.2 Regiões e zonas

```mermaid
flowchart TB
    subgraph regiao["Região São Paulo (sa-east-1)"]
        lb["Balanceador"]
        subgraph za["Zona A"]
            a["gateway, API, worker"]
            dbp[("PostgreSQL principal")]
        end
        subgraph zb["Zona B"]
            b["gateway, API, worker"]
            dbr[("PostgreSQL reserva")]
        end
        lb --> a & b
        a --> dbp
        b --> dbp
        dbp -. réplica síncrona .-> dbr
    end
    dbp -. cópia de segurança .-> fora[("Outra região")]
```

| Falha | Coberta? | Como |
|---|---|---|
| Uma réplica | Sim | O Kubernetes recria o Pod |
| Um nó | Sim | Réplicas espalhadas em nós e zonas diferentes |
| Uma zona | Sim | A outra zona assume; o banco é promovido |
| A região inteira | **Não** | Reconstrução a partir do código de infraestrutura e da cópia de segurança, com perda de até 24 horas de dados |

A região em São Paulo mantém a latência baixa e os dados pessoais no Brasil. A perda de até 24 horas supõe cópia diária para outra região e precisa ser aceita pelo negócio.

## 7.3 Doze fatores

| Fator | Aplicação na Loja Aurora |
|---|---|
| 1 Base de código | Um repositório, uma imagem por versão |
| 2 Dependências | Declaradas e com versão fixa |
| 3 Configuração | No ambiente e no cofre, nunca na imagem |
| 4 Serviços de apoio | Banco, cache e broker ligados por configuração |
| 5 Construir, lançar, executar | A esteira separa as três etapas |
| 6 Processos | API e worker sem estado; o estado fica nos serviços de apoio |
| 7 Vínculo de porta | A API expõe HTTP na própria porta |
| 8 Concorrência | Escala por réplicas, por tipo de processo |
| 9 Descartabilidade | Início rápido; ao receber `SIGTERM`, recusa trabalho novo e devolve o pendente |
| 10 Paridade | A mesma imagem em todos os ambientes |
| 11 Logs | Fluxo de eventos na saída padrão |
| 12 Administração | Migrações de banco como tarefa única da esteira |

## 7.4 Capacidade para o pico

O enunciado pede 120 pedidos por minuto; o [cenário Q1](1-contexto-e-qualidade.md) usa o dobro, 240. **Os valores por réplica são suposições a medir com teste de carga.**

| Grandeza | Cálculo |
|---|---|
| Fechamentos | 240 por minuto = 4 por segundo; com até 2 s cada, cerca de 8 simultâneos |
| Páginas de produto | 400 por segundo (100 visualizações por pedido, suposição) |
| Capacidade de uma réplica | 100 requisições por segundo (suposição) |
| Réplicas com 60% de uso | 404 ÷ 60 ≈ 7 |

| Situação | Réplicas da API |
|---|---|
| Dia comum | 4 (2 por zona) |
| Black Friday, aquecido antes | 8 (4 por zona) |
| Máximo da escala automática | 14 (7 por zona) |

Com a perda de uma zona na Black Friday, as 4 réplicas restantes ficam no limite da carga até a escala automática repor as demais.

- **Worker:** 240 eventos por minuto, para três consumidores, são cerca de 12 mensagens por segundo. Duas réplicas com até 10 mensagens em andamento cada atendem, se a chamada externa durar cerca de 1 s.
- **Banco:** cerca de 10 escritas por pedido dão 40 por segundo. O risco maior é o número de conexões quando a API escala, por isso há um limite de conexões por réplica.
- **Gargalo externo:** escalar a API não aumenta a capacidade do provedor de pagamento. O limite dele precisa ser confirmado antes da Black Friday.

## 7.5 Esteira de entrega e infraestrutura como código

```mermaid
flowchart LR
    pr["Alteração<br/>revisada"] --> testes["Testes, fronteiras,<br/>contratos, segredos"] --> imagem["Imagem<br/>por digest"] --> homolog["Homologação"] --> aprovacao["Aprovação de<br/>segunda pessoa"] --> prod["Produção<br/>gradual"]
```

- A infraestrutura é descrita em Terraform, de forma declarativa, com o estado guardado de forma remota e bloqueado durante a aplicação.
- Alterações manuais no console são tratadas como desvio e corrigidas pelo código.
- A mesma imagem passa de homologação para produção.

## 7.6 Rollout e rollback

- **Gradual**, com `maxUnavailable: 0` e `maxSurge: 1`: a réplica antiga só sai quando a nova está pronta.
- **Prontidão** decide se o Pod recebe tráfego. **Vitalidade** decide se ele deve ser reiniciado, e não consulta dependências externas.
- **Rollback:** voltar à revisão anterior (`kubectl rollout undo`), pela esteira.
- O rollback **não desfaz** migração de banco, mensagens publicadas nem chamadas a terceiros. Por isso as migrações são feitas em expandir e depois contrair: a versão anterior continua funcionando com o banco novo.
- Não há implantação na véspera nem durante a Black Friday, salvo correção.

## 7.7 Custo e dependência do provedor

Os custos ainda não foram orçados. A medida a acompanhar é o **custo por pedido**.

Componentes do custo: nós do cluster (inclusive ociosos), taxa do cluster gerenciado, banco com reserva, cache, broker, tráfego, telemetria e o tempo da equipe para operar.

| Dependência | Nível | Condição para rever |
|---|---|---|
| Kubernetes | Baixo: os manifestos são portáveis | — |
| PostgreSQL, Redis, RabbitMQ | Baixo: tecnologias abertas | Preço do gerenciado muito acima da alternativa |
| Cognito | Alto: usuários e fluxos ficam no provedor | Limite funcional ou custo por usuário inviável |
| Lambda e S3 | Médio | Função passar a ter carga constante |

## 7.8 Os seis Rs

| Parte atual | R | Atributo a melhorar | Restrição | Evidência para confirmar |
|---|---|---|---|---|
| Catálogo e vitrine | Rebuild | Desempenho no pico | Equipe pequena: fazer primeiro e por partes | Teste de carga (Q1) |
| Pedidos, pagamentos e estoque | Rebuild | Efeito único e consistência | Exige reconciliação | PoC 2 e conferência diária |
| Banco atual | Replatform | Disponibilidade | Supõe que o motor atual permite migrar | Ensaio de migração |
| Provedor, transportadora e emissor de nota | Retain | — | Sistemas de terceiros | Adaptadores e testes de contrato |
| Aplicação antiga | Retire | Custo de operar dois sistemas | Só após a fase 4 | Nenhum tráfego por um período combinado |

O enunciado não descreve a tecnologia da aplicação atual, então esta classificação é uma hipótese a confirmar com o código e os dados reais.
