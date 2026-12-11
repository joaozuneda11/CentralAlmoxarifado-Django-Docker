# Data model: Histórico dos pedidos de compra (spec 016)

Tudo no app `compras`, com migrations **novas** (a partir da `0009`), nunca regeneradas. Nenhum campo
existente muda de sentido. Os registros novos só recebem inserções: o código não os atualiza nem apaga, e
o admin os mostra só para leitura.

## Situação (calculada, não guardada) — PR 1

`compras/situacao.py`, puro. Entrada: `FotoPedido`; saída: `Situacao`.

| Tipo | Campos |
|---|---|
| `FotoItem` | `id`, `numero`, `codigo`, `unidade`, `controle` (`Q`/`T`), `quantidade`, `anulado`, `subpedido` (= `pedida`), `ja_entrou`, `saldo_scpi`, `presente` (`ausente_desde` nulo), `posicao_em` (início da importação que a gravou), `recebido_central` (soma dos `ItemRecebimento` de recebimentos `LANCADO`) |
| `FotoPedido` | `exercicio`, `exercicio_atual`, `presente`, `itens`, `tem_recebimento_aberto`, `tem_trava`, `modo` (`completo`/`filtrado`, R12), `ausente_em_completa` (PR 4) |
| `Situacao` | `codigo`, `rotulo`, `origem` (`scpi` com data, ou `deduzida`), `misto` (acrescenta "quanto aos itens por quantidade"), `de_outro_exercicio`, `item_ausente` (ids) |

Códigos: `com_saldo` (com os subestados de hoje: `disponivel`, `travado`, `precisa_conferencia`),
`concluido`, `concluido_deduzido`, `anulado`, `subpedido`, `controle_valor`, `nao_confirmada`,
`excluido`. Mapeamento para filtros: research R3.

Regras: matriz da spec (P1, ordem 1–8) em `situacao_completa`; regra de P2 em `situacao_filtrada`.
Com saldo continua sendo decidido por `regras.disponibilidade` e pelos subestados de
`consultas.estado_do_pedido`, para SC-006.

## Entregas (calculadas) — PR 1

`compras/entregas.py`, puro.

| Tipo | Campos |
|---|---|
| `Entrega` | `data`, `origem` (`central`/`fora`), `nf` (ou `None` → "Sem NF"), `requisicao`, `recebimento_id`/`rotulo`, `linhas: [(codigo, unidade, quantidade, item_numero \| None, candidatos: [numeros])]` |
| `ResumoItem` | `recebido_central`, `ultima_entrada`, `diferenca_scpi` (ou `None` quando ambíguo) |
| `DiferencaCodigo` | `codigo`, `unidade`, `diferenca` — só quando o código é ambíguo e as unidades batem |

## Mudanças nos modelos existentes

| Modelo | Mudança | PR |
|---|---|---|
| `PedidoCompra` | `criado_por`: FK nula para `catalogo.Importacao` (`PROTECT`, `related_name="+"`), preenchida quando a importação cria o pedido | 2 |
| `PedidoCompra` | `revisita_pendente`: booleano, padrão falso; verdadeiro quando a importação cria o pedido, falso quando a revisita dele conclui (FR-027) | 3 |
| `Recebimento` | índice em `nf` | 1 |
| `RequisicaoEntradaOficial` | índice em `nf` | 1 |
| `EntradaForaDoCentral` | `sem_reserva`: booleano, padrão falso (D5, R14) | 3 |

## Registros novos — PR 2

### `MudancaItemPedido`

| Campo | Tipo | Nota |
|---|---|---|
| `item` | FK `ItemPedidoCompra`, `PROTECT` | |
| `pedido` | FK `PedidoCompra`, `PROTECT` | redundante, para o índice da linha do tempo |
| `importacao` | FK `Importacao`, `PROTECT` | |
| `momento` | DateTime | início da importação |
| `campo` | choices `quantidade`, `anulado`, `subpedido`, `ja_entrou`, `saldo` | |
| `antes` | Decimal(18,6), nulo | nulo = posição inicial |
| `depois` | Decimal(18,6) | |

Índice `(pedido, momento, id)`. Única `(item, importacao, campo)` (a mesma importação não grava duas vezes).

### `TransicaoPedido`

| Campo | Tipo | Nota |
|---|---|---|
| `pedido` | FK, `PROTECT` | |
| `item` | FK nula, `PROTECT` | preenchido em item ausente/voltou |
| `importacao` | FK `Importacao`, `PROTECT` | |
| `momento` | DateTime | início da importação |
| `tipo` | choices `SAIU`, `VOLTOU`, `ITEM_AUSENTE`, `ITEM_VOLTOU`, `EXCLUIDO` (todos já no PR 2; o `EXCLUIDO` só é gravado a partir do PR 4, sem migration nova) | |

Índice `(pedido, momento, id)`.

### `ClassificacaoPedido`

| Campo | Tipo | Nota |
|---|---|---|
| `pedido` | FK, `PROTECT` | |
| `momento` | DateTime | |
| `importacao` | FK nula `Importacao`, `PROTECT` | a que causou, quando a causa é uma importação |
| `recebimento` | FK nula `Recebimento`, `PROTECT` | o que causou, quando a causa é um serviço de recebimento (R10); exatamente um dos dois é preenchido (`CheckConstraint`) |
| `situacao` | código de `Situacao` | |
| `origem` | `scpi`/`deduzida` | |
| `anterior` | código, vazio na inicial | |
| `tipo` | `INICIAL` (pedido sem classificação anterior: na primeira execução, ao aparecer depois ou, por `garantir_inicial`, antes de um serviço de recebimento mudá-lo), `MUDOU`, `CONFIRMADA` (deduzida → concluído pelo SCPI), `REVISTA` (deduzida → outra) | |

Índice `(pedido, momento, id)`. A última por pedido é a referência da comparação (R10).

### `AlteracaoRecebimento`

| Campo | Tipo | Nota |
|---|---|---|
| `recebimento` | FK `Recebimento`, `PROTECT` | |
| `pedido` | FK, `PROTECT` | para o índice |
| `versao` | inteiro | a versão gravada pela alteração |
| `momento` | DateTime | |
| `autor` | FK usuário, `PROTECT`, nulo | nulo só no `legado` |
| `legado` | booleano | criado pela migration `compras/0011` a partir do `alterado_em` existente (passo de dados depois do esquema), com `tipo=CANCELADO` no recebimento cancelado e `ALTERADO` nos demais; o código nunca grava `legado=True` |
| `tipo` | `ALTERADO`, `CANCELADO` | |
| `motivo` | texto curto | o do cancelamento |

Índice `(pedido, momento, id)`.

## Esboço — PR 3/PR 4

### `ImportacaoPedidos` (R13)

OneToOne com `Importacao` (tipo `PEDIDOS_COMPRA`): `filtro` (`com_saldo`, `todos`), `completa` (bool).
As importações antigas ficam sem a linha = filtradas, não completas (migration de dados não necessária).

## Fontes de cada evento da linha do tempo

A tabela "Fontes dos eventos" da spec é o contrato; este modelo a cobre assim: primeira aparição
(`criado_por`), posição e mudança (`MudancaItemPedido`), saída/volta/exclusão (`TransicaoPedido`),
classificação (`ClassificacaoPedido`), alteração e cancelamento (`AlteracaoRecebimento`, e no legado o
estado do `Recebimento`), e o que já existe (`Recebimento.preparado_em`, `TentativaEntrada`,
`ConferenciaRecebimento`, `EntradaForaDoCentral` com a requisição, `TravaPedido`).
