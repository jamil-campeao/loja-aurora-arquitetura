# ADR-004 — Aplicar políticas no gateway e no chassi, com implantação automatizada e observabilidade padrão

- **Estado:** aceita
- **Data:** 2026-12-30

## Contexto

Três times alteram o mesmo backend. Foram necessários dois dias para achar em qual sistema um pedido falhou (I6). Há dados pessoais sob a LGPD e não há time de infraestrutura. É preciso decidir onde cada política é aplicada, quem emite identidade e como se verifica o que está em produção.

## Forças

- Rastrear um pedido em minutos.
- Não duplicar nem contradizer regras entre camadas.
- Pouca operação para a equipe.
- Proteger credenciais e dados pessoais.
- Saber, com certeza, qual versão está executando.

## Alternativas

| Tema | Alternativa | Vantagem | Desvantagem |
|---|---|---|---|
| Políticas | Cada módulo implementa as suas | Autonomia | Regras divergentes e difíceis de auditar |
| Políticas | **Gateway para o que é comum, chassi para o resto** | Um lugar por regra | Gateway e chassi precisam de dono |
| Políticas | Service mesh | mTLS e métricas sem código | Operação alta para poucos processos |
| Identidade | **OIDC gerenciado** | Sem senhas na loja | Dependência do provedor |
| Identidade | Keycloak próprio | Portabilidade | Serviço crítico a operar |
| Identidade | Login próprio | Sem terceiro | Todo o risco de credenciais no código |
| Borda | **Gateway sem BFF** | Uma camada a menos | App e site presos à mesma API |
| Telemetria | **OpenTelemetry com serviço gerenciado** | Padrão aberto e pouca operação | Custo por volume |
| Telemetria | Pilha própria | Sem custo por volume | Mais sistemas a operar |
| Telemetria | Ferramentas do provedor | Integração pronta | Maior dependência |

### Comparação pelas mesmas forças

**Sim**: atende. **Parte**: atende com ressalva. **Não**: não atende. A avaliação é qualitativa, sem medição.

| Tema e alternativa | Rastrear (I6) | Regras sem duplicação | Operação | Credenciais e dados | Versão em produção |
|---|---|---|---|---|---|
| Políticas: cada módulo | Não | Não | Parte | Parte | — |
| Políticas: **gateway e chassi** | Sim | Sim | Parte | Sim | — |
| Políticas: service mesh | Parte | Parte | Não | Sim | — |
| Identidade: **gerenciada** | — | Sim | Sim | Sim | — |
| Identidade: Keycloak | — | Sim | Não | Parte | — |
| Identidade: própria | — | Parte | Não | Não | — |
| Borda: **só gateway** | — | Sim | Sim | — | — |
| Borda: gateway e BFF | — | Parte | Não | — | — |
| Telemetria: **OpenTelemetry gerenciado** | Sim | — | Sim | Parte | — |
| Telemetria: pilha própria | Sim | — | Não | Sim | — |
| Telemetria: do provedor | Parte | — | Sim | Sim | — |
| Implantação: manual | — | — | Parte | Parte | Não |
| Implantação: **só pela esteira** | — | — | Sim | Sim | Sim |

**O que decide:** um lugar por regra e pouca operação. **Custo aceito:** a telemetria gerenciada leva dados operacionais a um terceiro, por isso os logs não registram dado pessoal. O travessão indica que a força não distingue as alternativas do tema.

## Decisão

- Identidade em provedor OIDC gerenciado.
- Gateway Kong para autenticação, cota por aplicação e correlação; chassi e API para escopo, cota por cliente e resiliência; regras de negócio no domínio.
- Sem BFF e sem service mesh.
- mTLS entre gateway e API; segredos em cofre.
- OpenTelemetry com serviço gerenciado; SLO de 99,9% ao mês para finalizar compra.
- Implantação somente pela esteira, com imagem imutável e flags de uso único.

### O que o caso Knight Capital acrescenta

Em 1º de agosto de 2012, a Knight Capital negociou 397 milhões de ações sem pedido de clientes em cerca de 45 minutos e perdeu mais de 460 milhões de dólares. Segundo a ordem da SEC usada pelo curso:

- a implantação foi manual em oito servidores e um deles não recebeu o código novo, sem revisão de uma segunda pessoa;
- uma flag antiga foi reaproveitada e ativou, nesse servidor, um código desativado anos antes e nunca removido;
- mensagens de aviso foram enviadas a funcionários que em geral não as revisavam;
- a tentativa de retorno espalhou o defeito para os demais servidores;
- os controles existentes não interromperam o sistema automaticamente.

Daí saem regras concretas desta decisão: implantação automatizada com o mesmo digest em todas as réplicas, revisão por segunda pessoa, flags nunca reaproveitadas, código desativado removido, alerta com dono, retorno ensaiado e chave de desligamento para a finalização de compra.

## Consequências

**Positivas**

- Cada política tem um lugar conhecido.
- Um pedido pode ser seguido do clique até o consumidor do evento.

**Negativas**

- O gateway pode virar ponto único de falha; precisa de mais de uma instância.
- Provedor de identidade indisponível impede novos logins.
- Custo de telemetria cresce com o tráfego.
- A regra de flags e de revisão acrescenta trabalho a cada entrega.

**Riscos aceitos**

- Cota local no gateway não é exata com várias instâncias.
- A rotação das chaves do provedor no Kong ainda precisa ser validada.

## Evidências

- [Parte 5](../docs/5-governanca.md).
- [PoC 1](../poc/1-api-de-pedidos/evidencia.md): 401, 403, 429 e correlação no log.
- Não demonstrados até aqui: mTLS, cofre de segredos, traces, métricas e SLO.

## Revisão

Reavaliar se o orçamento de erro se esgotar em dois meses seguidos, se o custo de telemetria crescer mais que o número de pedidos, se o app e o site divergirem a ponto de justificar um BFF ou se surgirem serviços separados que justifiquem um service mesh.
