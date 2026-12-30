# 2. Estilo e estrutura

## 2.1 Estilo inicial: monólito modular

O backend começa como **um único implantável**, dividido em módulos com interface pública própria. A decisão e as alternativas estão no [ADR-001](../adr/ADR-001-estilo-inicial.md).

Regras dos módulos:

1. Um módulo só usa outro pela interface pública dele ou por eventos.
2. Cada conjunto de dados tem um único módulo que escreve nele.
3. Nenhum módulo lê as tabelas de outro.
4. As fronteiras são verificadas no CI. Em Python, com `import-linter`; a violação reprova a alteração.

Sem a quarta regra, a divisão em pastas não garante fronteira e o acoplamento volta.

## 2.2 Diagrama de módulos

```mermaid
flowchart TB
    subgraph backend["Backend da Loja Aurora (um implantável)"]
        catalogo["Catálogo"]
        carrinho["Carrinho"]
        pedidos["Pedidos"]
        pagamentos["Pagamentos"]
        estoque["Estoque"]
        entrega["Entrega"]
        nota["Nota fiscal"]
        notificacoes["Notificações"]

        carrinho -->|consulta preço e item| catalogo
        pedidos -->|lê itens| carrinho
        pedidos -->|reserva e libera| estoque
        pedidos -->|autoriza| pagamentos
        pedidos -. PedidoConfirmado .-> entrega
        pedidos -. PedidoConfirmado .-> nota
        pedidos -. PedidoConfirmado .-> notificacoes
    end

    pagamentos --> provedor["Provedor de pagamento"]
    entrega --> transportadora["Transportadora"]
    nota --> emissor["Emissor de nota fiscal"]
```

Linhas cheias são chamadas à interface pública; linhas tracejadas são eventos.

Entrega, nota fiscal e notificações reagem ao pedido já confirmado. Assim, a indisponibilidade da transportadora não interrompe a compra (incidente I4). O mecanismo dos eventos é definido na parte 6.

## 2.3 Módulos e responsáveis

| Módulo | É dono de | Time proposto |
|---|---|---|
| Catálogo | Produtos, preços, importação do fornecedor | A |
| Carrinho | Itens escolhidos antes da compra | A |
| Pedidos | Pedido e seu estado; coordena o fechamento | B |
| Pagamentos | Autorizações e referência do provedor (sem dados do meio de pagamento) | B |
| Nota fiscal | Notas emitidas | B |
| Estoque | Saldo e reservas | C |
| Entrega | Remessas e adaptadores de transportadora | C |
| Notificações | Mensagens enviadas ao cliente | C |

A atribuição aos times é uma proposta, a ser ajustada ao conhecimento de cada um.

## 2.4 Importação do catálogo como pipes and filters

O catálogo do fornecedor é processado por uma sequência de filtros independentes, fora do caminho das requisições dos clientes.

```mermaid
flowchart LR
    arquivo["Arquivo do<br/>fornecedor"] --> ler["Ler"] --> validar["Validar"] --> normalizar["Normalizar"] --> enriquecer["Enriquecer"] --> gravar["Gravar"] --> catalogo[("Catálogo")]
    ler & validar & normalizar & enriquecer -. linha rejeitada .-> rejeicoes["Relatório de<br/>rejeições"]
```

| Filtro | Entrada | Saída | Rejeita quando |
|---|---|---|---|
| Ler | Arquivo | Linhas brutas | A linha não pode ser interpretada |
| Validar | Linha bruta | Item com campos obrigatórios | Falta código, nome ou preço, ou o preço não é positivo |
| Normalizar | Item válido | Item com unidades, moeda e categorias da loja | Unidade ou categoria desconhecida |
| Enriquecer | Item normalizado | Item completo para a vitrine | Falta dado exigido para publicar |
| Gravar | Item completo | Item criado ou atualizado | — |

- Os filtros não guardam estado entre linhas e podem ser testados isoladamente.
- **Uma linha inválida é rejeitada sozinha** e o restante do lote segue. A rejeição registra lote, número da linha, etapa e causa.
- A gravação usa o código do item como chave, de modo que reprocessar o arquivo não duplica produtos.
- **Consequência aceita:** o catálogo pode ficar parcialmente atualizado até a correção das linhas rejeitadas.
- **Limite:** um arquivo com muitos erros não é interrompido automaticamente. Alguém precisa olhar o relatório.

## 2.5 O que este estilo não resolve sozinho

- **Disputa pelo banco (I1):** módulos separados ainda podem compartilhar o mesmo servidor de banco. A separação dos dados e da leitura da vitrine é decidida na parte 4.
- **Escala:** todas as réplicas levam todos os módulos. O dimensionamento é tratado na parte 7.
- **Implantação:** os três times compartilham a mesma esteira e a mesma versão.
