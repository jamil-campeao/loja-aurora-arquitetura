# ADR-002 — Expor REST com OpenAPI, versão na URL e atrás de um gateway

- **Estado:** aceita
- **Data:** 2026-12-30

## Contexto

Site, aplicativo e um marketplace parceiro consomem o backend. Coletores do centro de distribuição precisam trabalhar com rede instável. Uma mudança de nome de campo já fez o aplicativo antigo deixar de exibir pedidos (I5), e um clique duplo gerou dois pedidos (I2). Este registro cobre o estilo das APIs e a evolução do contrato; os eventos internos são decididos no ADR-005.

## Forças

- **Evolução de contrato:** consumidores que a loja não atualiza quando quer.
- **Efeito único:** repetir a finalização não pode duplicar pedido nem cobrança.
- **Desempenho:** p95 de "Finalizar compra" ≤ 2 s a 240 pedidos por minuto (Q1).
- **Operação:** uma equipe sem especialistas em infraestrutura.
- **Integração do parceiro:** tecnologia acessível a quem está fora da empresa.

## Alternativas

| Alternativa | Como funciona | Atende | Riscos |
|---|---|---|---|
| REST com OpenAPI | Recursos HTTP/JSON e um contrato verificável | Parceiro, operação, evolução aditiva | Cliente recebe campos a mais ou faz mais de uma chamada |
| GraphQL para site e app, REST para o parceiro | O cliente escolhe os campos | Telas variadas | Dois estilos, autorização por campo, consultas N+1 |
| gRPC | Contratos Protobuf sobre HTTP/2 | Eficiência e tipos | Navegador e parceiro exigem adaptação |
| WebSocket | Canal aberto nos dois sentidos | Acompanhamento em tempo real | Reconexão, ordem e conexões abertas no pico |

Para a resposta de "Finalizar compra": sempre síncrona (um provedor lento ameaça o Q1), sempre assíncrona com 202 (o cliente sempre consulta de novo) ou 201 no prazo e 202 quando demorar.

### Comparação pelas mesmas forças

**Sim**: atende. **Parte**: atende com ressalva. **Não**: não atende. A avaliação é qualitativa, sem medição.

| Alternativa | Evolução de contrato | Efeito único | Desempenho (Q1) | Operação | Integração do parceiro |
|---|---|---|---|---|---|
| **REST com OpenAPI** | Parte | Sim | Parte | Sim | Sim |
| GraphQL e REST | Sim | Sim | Parte | Não | Sim |
| gRPC | Sim | Sim | Sim | Parte | Não |
| WebSocket | Não | Parte | Parte | Não | Não |

**O que decide:** operação e parceiro. **Custo aceito:** REST só evolui sem versão nova em mudanças aditivas, e gRPC seria mais eficiente. O efeito único vem da chave de idempotência e quase não diferencia as alternativas.

## Decisão

- REST com OpenAPI para todos os consumidores; coletores enviam leituras em lote.
- `POST /v1/pedidos` com `Idempotency-Key` obrigatória, respondendo **201**, ou **202** quando o pagamento não responder no prazo.
- Mudanças aditivas em `/v1`; incompatíveis em `/v2`. Aplicativo abaixo da versão mínima recebe `426`; o marketplace tem 90 dias após o aviso.
- Borda com Kong sem banco.

### O que o caso da API do Twitter acrescenta

A API aberta atraiu clientes de terceiros entre 2006 e 2010. Em 2012, a versão 1.1 passou a exigir autenticação em cada endpoint, impôs limites de taxa e um teto de 100 mil tokens a clientes de terceiros, com seis meses para migrar. Em 2023, o fim do acesso gratuito foi anunciado com cerca de sete dias de antecedência.

Duas lições são usadas aqui:

1. **A API é um contrato com quem depende dela.** Por isso o marketplace recebe prazo declarado e a mudança incompatível ganha nova versão.
2. **Depender de API de terceiro é um risco a registrar.** O provedor de pagamento e a transportadora ficam atrás de adaptadores, para limitar o custo de troca. A transportadora tem meta de 5 dias úteis (Q4); o custo de trocar o provedor de pagamento ainda precisa ser estimado, pois envolve também o site e o aplicativo.

O caso também separa o limite de taxa, que protege a infraestrutura, do teto de tokens, que protegia o modelo de negócio. As cotas da Loja Aurora são do primeiro tipo.

## Consequências

**Positivas**

- Um estilo e um contrato para testar e documentar.
- Repetições seguras na finalização.

**Negativas**

- Durante uma transição, `/v1` e `/v2` são mantidas ao mesmo tempo.
- O cliente precisa tratar dois resultados de finalização (201 e 202).
- Usuários com aplicativo antigo são bloqueados até atualizar.
- O gateway é mais um componente a operar e um ponto único de falha se tiver uma só instância.

**Riscos aceitos**

- Aplicativos já publicados podem não entender o `426`; o mecanismo vale a partir da primeira versão que o trate.

## Evidências

- [openapi.yaml](../docs/openapi.yaml) e [parte 3](../docs/3-apis-e-integracoes.md).
- [PoC 1](../poc/1-api-de-pedidos/evidencia.md): respostas conferidas contra o contrato, mesmo pedido para a mesma chave, 200, 401, 403, 429 e 426. A latência não foi medida.

## Revisão

Reavaliar se o aplicativo passar a fazer muitas chamadas para montar uma tela e isso comprometer o Q1; se o parceiro exigir outro protocolo; ou se o acompanhamento do pedido precisar de atualização imediata.
