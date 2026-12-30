# ADR-001 — Começar o novo backend como um monólito modular

- **Estado:** aceita
- **Data:** 2026-12-30

## Contexto

A aplicação única da Loja Aurora atende site, aplicativo e marketplace e será substituída. A equipe tem três times de cinco pessoas e nenhum time de infraestrutura. Há 3 mil pedidos por dia, com pico registrado de 120 por minuto, e o projeto dimensiona para 240 ([cenário Q1](../docs/1-contexto-e-qualidade.md)).

Este registro decide a organização inicial do backend. Persistência, comunicação por eventos e implantação são decididas nos registros seguintes.

## Forças

- **Operação:** cada unidade implantável a mais precisa ser operada por quem também desenvolve.
- **Fronteiras entre capacidades:** busca, carrinho e pedido hoje disputam os mesmos recursos (I1).
- **Modificabilidade:** integrar uma transportadora em até 5 dias úteis, alterando só o adaptador (Q4).
- **Consistência:** nenhum pedido confirmado sem reserva de estoque (Q2).
- **Autonomia dos times:** três times trabalhando ao mesmo tempo.

## Alternativas

### Manter a aplicação atual

A aplicação única segue como está, corrigindo os incidentes um a um. Evita o custo e o risco de migrar. Os incidentes mostram que ela disputa recursos entre capacidades, vende itens esgotados e para junto com a transportadora. A estrutura interna dela não é conhecida, então a avaliação abaixo se baseia só nesses incidentes.

### Camadas

Apresentação, aplicação, domínio e persistência para o sistema inteiro. É a opção mais simples de construir e operar. Não cria fronteira entre capacidades: uma mudança em entrega atravessa as mesmas camadas que pedidos, e os três times disputam os mesmos arquivos.

### Microkernel

Um núcleo estável com plugins para transportadoras, meios de pagamento e marketplaces. Atende bem o Q4. As capacidades principais (pedido, estoque, pagamento) compartilham estado e não são extensões de um núcleo, o que tenderia a inchar o núcleo.

### Monólito modular

Um implantável com um módulo por capacidade, interface pública, um único escritor por dado e verificação de fronteiras no CI. Mantém uma só operação e permite reservar estoque sem chamada de rede entre módulos. Os times continuam compartilhando a implantação.

### Microsserviços desde o início

Cada capacidade como serviço com dados próprios. Dá autonomia de implantação e escala independente. Exige operar rede, falha parcial, várias esteiras e consistência distribuída com uma equipe sem especialistas em infraestrutura, antes de as fronteiras terem sido testadas.

### Comparação pelas mesmas forças

**Sim**: atende. **Parte**: atende com ressalva. **Não**: não atende. A avaliação é qualitativa, sem medição.

| Alternativa | Operação | Fronteiras | Modificabilidade (Q4) | Consistência (Q2) | Autonomia dos times |
|---|---|---|---|---|---|
| Manter a aplicação atual | Sim | Não | Não | Não | Não |
| Camadas | Sim | Não | Parte | Sim | Não |
| Microkernel | Sim | Parte | Sim | Sim | Parte |
| **Monólito modular** | Sim | Sim | Sim | Sim | Parte |
| Microsserviços | Não | Sim | Sim | Parte | Sim |

**O que decide:** contra o microkernel, as fronteiras entre as capacidades principais; contra os microsserviços, a operação. **Custo aceito:** autonomia apenas parcial dos times.

## Decisão

Adotar o **monólito modular**, com oito módulos, um por capacidade do escopo. Dentro dele, usar adaptadores para os sistemas externos e pipes and filters na importação do catálogo.

A escolha segue o critério de usar o menor grau de distribuição que preserve a autonomia necessária.

### O que o caso Prime Video acrescenta

Um serviço de monitoramento de vídeo do Prime Video começou com componentes serverless (Step Functions, Lambda e S3) e atingiu o limite de escala em cerca de 5% da carga esperada. O custo vinha das transições de estado e das chamadas ao S3, isto é, da coordenação e da movimentação de dados entre componentes. Ao reunir as partes em um processo, mantendo a mesma arquitetura lógica, a equipe relatou redução de custo de infraestrutura de mais de 90%.

A lição usada aqui é que **a divisão lógica e a divisão em processos são decisões separadas**: a Loja Aurora pode ter módulos bem delimitados sem pagar o custo de separá-los pela rede.

O caso não prova que monólitos são melhores que microsserviços. Ele trata de um serviço de uma equipe, com um fluxo intensivo de dados, e os próprios autores dizem que a escolha depende de cada caso.

## Consequências

**Positivas**

- Uma esteira, um artefato e um conjunto de logs para operar.
- Reserva de estoque e criação do pedido sem chamada de rede entre módulos.
- Um módulo com fronteira respeitada pode ser extraído depois.

**Negativas**

- Um defeito pode derrubar todas as capacidades.
- A escala é do conjunto, mesmo que só a vitrine esteja sob carga.
- Os três times precisam coordenar versões e implantações.

**Trabalho adicional**

- Configurar `import-linter` no CI.
- Definir na parte 4 como a leitura da vitrine deixa de disputar o banco com o pedido (I1).

**Riscos aceitos**

- O estilo, sozinho, não resolve o incidente I1.

## Evidências

- [Diagrama de módulos e regras de fronteira](../docs/2-estilo-e-estrutura.md).
- A [PoC 1](../poc/1-api-de-pedidos/evidencia.md) verifica por teste a dependência entre camadas, não as fronteiras entre os oito módulos.
- Não executados: verificação de fronteiras entre módulos com `import-linter` e teste de carga do cenário Q1.

## Revisão

Reavaliar a extração de um módulo quando houver pelo menos uma destas evidências medidas:

- o teste de carga ou a produção não atingir o Q1 por causa de um módulo específico;
- um módulo precisar de cadência de implantação diferente da dos demais;
- incidentes causados por um módulo derrubarem outros repetidamente;
- os times passarem a se bloquear com frequência na mesma implantação.

Um novo ADR que substitua este deve apontar para cá, e este passa ao estado "substituída".
