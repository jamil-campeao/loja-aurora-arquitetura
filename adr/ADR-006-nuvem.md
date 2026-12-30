# ADR-006 — Executar em Kubernetes gerenciado na região de São Paulo, com rollout gradual

- **Estado:** aceita
- **Data:** 2026-12-30

## Contexto

O backend tem gateway, API e worker ([ADR-003](ADR-003-servicos-e-dados.md)) e depende de banco, cache e broker. São três times sem especialistas em infraestrutura, com pico projetado de 240 pedidos por minuto e dados pessoais sob a LGPD.

## Forças

- Continuar vendendo com a queda de uma réplica, de um nó ou de uma zona.
- Escalar na Black Friday sem pagar o pico o ano todo.
- Publicar sem reduzir capacidade e voltar atrás rapidamente.
- Pouca operação para a equipe.
- Portabilidade e custo previsível.

## Alternativas

| Tema | Alternativa | Vantagem | Desvantagem |
|---|---|---|---|
| Execução | **Kubernetes gerenciado** | Portável; rollout, rollback e reposição de Pods nativos | Maior custo de aprendizado e de operação |
| Execução | ECS com Fargate | Sem nós para operar | Próprio da AWS |
| Execução | Plataforma gerenciada de aplicação | Operação mínima | Menos controle de rede e de rollout |
| Execução | Uma máquina virtual em um provedor de hospedagem | Barata e simples | Ponto único de falha, sem segunda zona, e banco e broker operados pela equipe |
| Região | **Uma região, duas ou mais zonas** | Cobre a queda de zona | Não cobre a queda da região |
| Região | Duas regiões | Cobre a queda da região | Custo quase dobrado e replicação a operar |
| Publicação | **Gradual** | Simples e sem perda de capacidade | Duas versões convivem |
| Publicação | Azul e verde | Volta imediata | Capacidade dobrada na publicação |
| Publicação | Canário | Detecta defeito com pouco tráfego | Exige automação de análise |

### Comparação pelas mesmas forças

**Sim**: atende. **Parte**: atende com ressalva. **Não**: não atende. A avaliação é qualitativa, sem medição.

**Execução**

| Alternativa | Falha de réplica, nó e zona | Escalar no pico | Publicar e voltar | Operação | Portabilidade e custo |
|---|---|---|---|---|---|
| **Kubernetes gerenciado** | Sim | Sim | Sim | Não | Parte |
| ECS com Fargate | Sim | Sim | Sim | Sim | Não |
| Plataforma de aplicação | Sim | Sim | Parte | Sim | Não |
| Uma máquina virtual | Não | Não | Parte | Não | Parte |

**Região**

| Alternativa | Falha de zona | Falha de região | Custo | Operação |
|---|---|---|---|---|
| **Uma região, duas ou mais zonas** | Sim | Não | Sim | Sim |
| Duas regiões | Sim | Sim | Não | Não |

**Publicação**

| Alternativa | Sem perda de capacidade | Retorno rápido | Custo | Operação |
|---|---|---|---|---|
| **Gradual** | Sim | Parte | Sim | Sim |
| Azul e verde | Sim | Sim | Não | Parte |
| Canário | Sim | Sim | Parte | Não |

**O que decide:** o ECS é melhor em operação, que pesa muito para esta equipe. O Kubernetes foi escolhido pela portabilidade. **Custo aceito:** aprendizado e operação maiores, com o gatilho de revisão abaixo.

## Decisão

- **EKS** para gateway, API e worker; serviços gerenciados para banco, cache, broker e identidade.
- **Função** apenas para as miniaturas do catálogo.
- **São Paulo, com duas ou mais zonas** e cópia de segurança em outra região.
- **Rollout gradual** (`maxUnavailable: 0`), com rollback de revisão.
- Infraestrutura em **Terraform**.

### O que o caso iFood acrescenta

Segundo o material do curso, o iFood foi para a AWS porque a engenharia gastava tempo provisionando link e servidores. Migrou por etapas: e-mail, depois filas e mensageria, depois os microsserviços um a um, e só então o restante. Mais tarde adotou Kubernetes gerenciado, com redução de custo de 40% informada pelo provedor.

Daí vêm duas orientações: usar serviço gerenciado para devolver tempo à equipe e migrar em etapas, o que o padrão estrangulador já prevê.

A escala do iFood é muito maior, e os números vêm de fornecedores. O caso não demonstra que Kubernetes seja a opção mais barata para a Loja Aurora.

## Consequências

**Positivas**

- Pods caídos são repostos automaticamente e a queda de uma zona não para a loja.
- Os mesmos manifestos rodam localmente e em produção.

**Negativas**

- Kubernetes pede conhecimento que a equipe ainda não tem, e é mais trabalhoso que o ECS.
- A queda da região para a loja.
- Custo fixo de cluster e de serviços com réplica, mesmo com pouco tráfego.
- Duas versões convivem durante o rollout.

**Trabalho adicional**

- Treinar ao menos duas pessoas por time na operação básica do cluster.

**Riscos aceitos**

- Perda de até 24 horas de dados em uma falha de região.
- Capacidade por réplica ainda não medida.

## Evidências

- [Parte 7](../docs/7-nuvem-e-implantacao.md).
- [PoC 3](../poc/3-implantacao/evidencia.md): Pod recriado, `rollout undo`, miniatura gerada e mensagem na DLQ, em cluster local de um nó e AWS simulada.
- Não demonstrados: falha de zona, carga no pico e custo.

## Revisão

Reavaliar em seis meses de operação, ou antes, se o cluster consumir mais de um quinto do tempo de um time, se o custo por pedido subir de forma continuada ou se o negócio não aceitar a parada em uma falha de região. Nesse caso, ECS com Fargate é a primeira alternativa de execução a comparar.
