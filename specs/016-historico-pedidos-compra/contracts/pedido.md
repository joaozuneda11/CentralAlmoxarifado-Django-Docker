# Contrato: página do pedido de compra (PR 1)

Rota `compras:pedido` (`/painel/compras/pedidos/<pk>/`), `GET`, permissão `contas.receber_compras`.
Abre o pedido em **qualquer situação** e de qualquer exercício (FR-013). O botão de receber só aparece
onde a spec 014 já o oferece; a rota `compras:receber` recusa o pedido de outro exercício (teste novo).

## Cabeçalho

- número, fornecedor, exercício;
- a situação e a origem (contrato da lista); no pedido misto, o sufixo "quanto aos itens por
  quantidade";
- "Posição do SCPI de dd/mm/aaaa hh:mm" (a última importação aceita do exercício) e, se o pedido está
  ausente, "Ausente do relatório desde dd/mm/aaaa".

## Itens (FR-007)

Uma linha por `ItemPedidoCompra`, na ordem do número do item.

| Coluna | Fonte | Nota |
|---|---|---|
| Material | código (mono) e nome do cadastro | o código comprado nunca é trocado pelo canônico; original oculto sem nome |
| Pedido | `quantidade` | com a unidade |
| Anulado | `anulado` | |
| Subpedido | `pedida` | |
| Já entrou (SCPI) | `ja_entrou` | com a data da posição do item |
| Recebido pelo Central | soma dos `ItemRecebimento` de recebimentos `LANCADO` (FR-008) | cancelado soma 0 |
| Última entrada | `ResumoItem.ultima_entrada` (R8) | traço se nenhuma |
| Saldo SCPI, reservado, saldo livre | `consultas.saldos_do_pedido`, como hoje | |
| Estoque atual | R7 | "12 · UN em dd/mm" com o código consultado quando difere do comprado ("pelo 006.011.021"); "Estoque indisponível"; zero com posição aparece "0" |
| Situação do item | disponível ou o motivo, como hoje | o item ausente diz "Item ausente do relatório", com a última posição e a data |

Itens `T` aparecem com os valores do SCPI e sem as colunas de quantidade recebida.

## Entregas (FR-010, FR-011)

Uma linha por recebimento `LANCADO` e por requisição externa distinta ligada ao pedido, ordenada por
data de entrada decrescente; no mesmo dia, Central antes de fora, depois pelo rótulo `RC-…` ou número da
requisição.

| Coluna | Central | Fora do Central |
|---|---|---|
| Data | `data_recebimento` | `DATAE` |
| Origem | "Central" com o link do `RC-…` | "Fora do Central" e o número da requisição |
| NF | a NF | a NF da requisição; vazia → "Sem NF" |
| Materiais | código, unidade, quantidade, item | idem; o código em mais de um item vira "Item do pedido não identificado (itens 1 e 3)" |

Sem nenhuma: "Nenhuma entrega identificada no Central." O recebimento cancelado não aparece em Entregas
(aparece na linha do tempo, PR 2).

## Diferenças para o SCPI (FR-012)

Abaixo de Entregas, só quando houver:
- por item, sem ambiguidade: "Quantidade no SCPI sem entrega identificada no Central: 40 UN (item 2)";
- com entrada ambígua: só o total do código e da unidade, se as unidades dos itens forem iguais **e** a unidade da entrada externa for conhecida e igual a elas; senão, nenhuma diferença para esse código;
- entregas acima do "Já entrou": "As entregas identificadas passam do 'Já entrou' da posição de dd/mm
  (item 2: 110 contra 100)", sinalizado como aviso.

Nenhuma diferença vira linha de Entregas, NF ou data.

## O que continua igual

Recebimentos do pedido (com os estados), travas abertas, entradas de fora, o botão de receber e a recusa.
