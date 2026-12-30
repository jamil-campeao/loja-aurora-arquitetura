# 1. Contexto e qualidade

## 1.1 Problema

A Loja Aurora vende utilidades domésticas e pequenos eletrônicos pela internet há oito anos. Uma única aplicação atende o site, o aplicativo e um marketplace parceiro. Este documento propõe o backend que a substitui.

| Dado | Valor |
|---|---|
| Itens no catálogo | 40 mil |
| Pedidos por dia, em média | 3 mil (cerca de 2 por minuto) |
| Pedidos na última Black Friday | 28 mil (média de cerca de 19 por minuto) |
| Pico registrado | 120 pedidos por minuto |
| Equipe de tecnologia | 3 times de 5 pessoas, sem time de infraestrutura |

O pico é cerca de 60 vezes a média diária. A equipe é pequena e não tem especialistas em infraestrutura, então cada componente a mais que precise ser operado é um custo a justificar.

### Escopo

- **Dentro:** catálogo, carrinho, pedidos, pagamentos, estoque, entrega, nota fiscal e notificações.
- **Fora:** recomendação de produtos, marketing e contabilidade.

### Restrições

- Dados pessoais seguem a LGPD.
- Dados do meio de pagamento ficam somente no provedor de pagamento.

## 1.2 Diagrama de contexto

```mermaid
flowchart LR
    cliente["Cliente<br/>(site e aplicativo)"]
    atendimento["Atendimento"]
    logistica["Operação logística<br/>(coletores do centro de distribuição)"]
    marketplace["Marketplace parceiro"]

    backend["<b>Backend da Loja Aurora</b><br/>catálogo, carrinho, pedidos, pagamentos,<br/>estoque, entrega, nota fiscal, notificações"]

    pagamento["Provedor de pagamento"]
    transportadora["Transportadora"]
    fiscal["Emissor de nota fiscal"]

    cliente -->|navega, compra, acompanha| backend
    atendimento -->|consulta pedidos| backend
    logistica -->|separa e expede| backend
    marketplace <-->|catálogo e pedidos| backend

    backend -->|autoriza pagamento| pagamento
    backend -->|solicita entrega| transportadora
    backend -->|emite nota| fiscal
```

## 1.3 Incidentes do último ano

| # | Incidente | Atributo afetado | Onde é tratado |
|---|---|---|---|
| I1 | Página de produto lenta na Black Friday: busca, carrinho e pedido disputam o mesmo banco | Desempenho e disponibilidade no pico | Cenário Q1; partes 4 e 7 |
| I2 | Clique duplo em "Finalizar compra" gerou dois pedidos e duas autorizações | Efeito único | Partes 3 e 6 |
| I3 | Site exibiu itens já vendidos; 312 pedidos cancelados por falta de produto | Consistência do estoque | Cenário Q2; parte 4 |
| I4 | Compra parada por 40 minutos com a transportadora fora do ar | Disponibilidade diante de falha externa | Parte 4 |
| I5 | Versão antiga do aplicativo deixou de exibir pedidos quando um campo mudou de nome | Evolução de contrato | Cenário Q3; parte 3 |
| I6 | Dois dias para descobrir em qual sistema um pedido falhou | Rastreabilidade | Parte 5 |

## 1.4 Cenários de qualidade

As medidas abaixo são metas escolhidas para este projeto. O enunciado fornece os números de carga, não as metas.

### Q1 — Pico de vendas (desempenho e disponibilidade)

| Campo | Descrição |
|---|---|
| Fonte | Clientes no site, no aplicativo e no marketplace |
| Estímulo | Navegação em produtos e finalização de 240 pedidos por minuto, o dobro do pico registrado |
| Ambiente | Black Friday, com os serviços externos disponíveis |
| Elemento | Página de produto e finalização de compra |
| Resposta | As duas operações continuam atendendo, sem que uma degrade a outra |
| **Medida** | p95 da página de produto ≤ 800 ms; p95 de "Finalizar compra" ≤ 2 s; menos de 1% de erros |

**Suposição a validar:** o enunciado não informa o volume de navegação. Para o teste de carga, supõem-se 100 visualizações de produto por pedido, ou seja, 24 mil por minuto (400 por segundo).

### Q2 — Última unidade disputada (consistência do estoque)

| Campo | Descrição |
|---|---|
| Fonte | Dois ou mais clientes |
| Estímulo | Finalizam ao mesmo tempo a compra da última unidade de um item |
| Ambiente | Pico de vendas |
| Elemento | Estoque e fechamento do pedido |
| Resposta | Apenas um pedido obtém a reserva; os demais são informados de que o item acabou antes da confirmação |
| **Medida** | Zero pedidos confirmados sem reserva de estoque; disponibilidade na vitrine defasada em no máximo 30 s |

### Q3 — Mudança incompatível de contrato

| Campo | Descrição |
|---|---|
| Fonte | Time de desenvolvimento |
| Estímulo | Publica uma mudança incompatível na API, como renomear um campo |
| Ambiente | Produção, com versões antigas do aplicativo em uso |
| Elemento | API e aplicativo |
| Resposta | A versão abaixo da mínima é bloqueada e recebe um pedido explícito de atualização; mudanças apenas aditivas não bloqueiam ninguém |
| **Medida** | 100% das chamadas de versões bloqueadas recebem o código de atualização obrigatória; zero telas vazias ou erros silenciosos |

**Consequência aceita:** quem não atualizar o aplicativo fica sem usá-lo até atualizar.

**Limites desta decisão:**

- As versões publicadas hoje podem não saber interpretar o pedido de atualização. O mecanismo só protege a partir da primeira versão que o implementar; até lá, a API mantém o contrato atual.
- O marketplace parceiro não é um aplicativo que se possa forçar a atualizar. Para ele, o contrato antigo permanece disponível por 90 dias após o aviso de mudança.

### Q4 — Nova transportadora (modificabilidade)

| Campo | Descrição |
|---|---|
| Fonte | Área de negócio |
| Estímulo | Pede a integração de uma nova transportadora |
| Ambiente | Tempo de desenvolvimento, com o sistema em produção |
| Elemento | Módulo de entrega |
| Resposta | Um time implementa um novo adaptador, sem alterar as regras de pedido |
| **Medida** | Até 5 dias úteis; alteração restrita ao adaptador e à sua configuração; o componente de pedidos não é reimplantado |

## 1.5 Tensões entre os atributos

| Tensão | Escolha | Custo aceito |
|---|---|---|
| Q1 × Q2: ler o estoque a cada página disputa recursos com o pico | A vitrine pode estar defasada em até 30 s; a consistência forte vale na reserva | O cliente pode ver disponível um item que acabou e ser avisado ao finalizar |
| Q1 × equipe: folga de 2x exige capacidade ociosa e testes de carga | Dimensionar para 240 pedidos por minuto | Custo de capacidade, tratado na parte 7 |
| Q3 × experiência do cliente: bloquear é simples para o time | Atualização forçada apenas em mudança incompatível | Cliente interrompido até atualizar |

## 1.6 Como verificar

| Cenário | Verificação | Situação |
|---|---|---|
| Q1 | Teste de carga a 240 pedidos por minuto e 400 visualizações por segundo, com p95 e taxa de erro | Não executado |
| Q2 | Concorrência sobre a última unidade: uma reserva, demais recusadas | Executada na [PoC 2](../poc/2-fechamento-de-pedido/evidencia.md), com SQLite; a defasagem da vitrine não foi medida |
| Q3 | Chamada com versão abaixo da mínima recebendo o código de atualização, e teste de contrato no CI | Chamada executada na [PoC 1](../poc/1-api-de-pedidos/evidencia.md); não há CI |
| Q4 | Revisão das alterações de uma integração: arquivos tocados e componentes reimplantados | Não executada |
