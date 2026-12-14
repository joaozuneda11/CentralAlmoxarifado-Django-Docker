# Contrato: lista de pedidos de compra (PR 1)

Rota `compras:pedidos` (`/painel/compras/`), `GET`, permissão `contas.receber_compras` (sem mudança em
`REGRAS_POR_ROTA`). A view só lê.

## Parâmetros

| Parâmetro | Valores | Padrão | Nota |
|---|---|---|---|
| `q` | texto | vazio | número do pedido (`514`, `00514/26`), fornecedor (código exato ou parte do nome), código do material (parte) e, **se for só dígitos**, NF (R4) |
| `filtro` | `""` (Com saldo), `aberto`, `travados`, `concluidos`, `anulados`, `outras`, `todos` | `""` | os três primeiros mantêm o valor de hoje, para links antigos |
| `exercicio` | ano (`2026`) ou `todos` | o ano corrente | valor desconhecido = o ano corrente |
| `pagina` | inteiro | 1 | 20 por página, como hoje |

Os quatro vão juntos em todo link da página (paginação, filtros, "Ver em Todos"), para nunca perder o
termo nem o exercício (SC-002).

## O que cada filtro mostra

Antes de buscar, contar ou paginar, a lista exclui somente os pedidos compostos exclusivamente
por serviços (CADPRO iniciado por `800.`) **sem pendência**. O pedido só de serviços com trava
aberta (`TravaPedido` sem `destravada_em`) ou com recebimento aberto (`PREPARADO`, `ERRO`,
`EM_LANCAMENTO`, `VERIFICAR`) não é excluído: entra em todo filtro que o alcançaria (Com recebimento aberto; Travados; Todos; e Com saldo, pelo
recebimento aberto ou, com a trava, por um serviço `Q` com saldo, porque a conta de "Com saldo" é a da
coluna Situação e não tira o serviço), para a pendência continuar achável e resolvível. Pedidos mistos continuam na lista em todos os filtros aplicáveis, inclusive
“Todos”.

| Filtro | Rótulo | Pedidos |
|---|---|---|
| `""` | Com saldo | a consulta de hoje, sem mudança (SC-006): presente com item `Q` com saldo, cadastrado e visível (o serviço `800.` conta, como na coluna Situação), ou com recebimento aberto |
| `aberto` | Com recebimento aberto | recebimento `PREPARADO`, `ERRO`, `EM_LANCAMENTO` ou `VERIFICAR`, em qualquer situação |
| `travados` | Travados | trava aberta, em qualquer situação |
| `concluidos` | Concluídos | situação `concluido` ou `concluido_deduzido` |
| `anulados` | Anulados ou excluídos | `anulado` ou `excluido`; no modo filtrado, vazio, com o aviso "Só aparecem depois que a importação completa dos pedidos for aprovada." |
| `outras` | Outras situações finais | `subpedido`, `controle_valor` ou `nao_confirmada` |
| `todos` | Todos | todos os pedidos do exercício (ou de todos, com `exercicio=todos`) |

`concluidos`, `anulados`, `outras` e `todos` calculam a situação pela regra pura (R2): o SQL
pré-seleciona os candidatos do exercício e do termo, a view calcula a situação de cada candidato e pagina
o que passou. Um teste confere que a pré-seleção nunca deixa de fora um pedido que a regra classificaria
no filtro.

## Busca por NF (FR-003)

- Ativa só quando `q` sem espaços é só dígitos; a NF buscada é `q.lstrip("0")` (vazia não casa).
- Casa, por **igualdade**:
  - `Recebimento.nf` de qualquer estado, inclusive `CANCELADO`;
  - `RequisicaoEntradaOficial.nf` das requisições ligadas a uma `EntradaForaDoCentral` do pedido.
- Os dois lados já são guardados sem zeros à esquerda (spec 014). `1234` e `001234` casam a NF 1234;
  `12345` não.
- A NF é somada às outras condições com OU; um pedido aparece uma vez (`distinct`).

## Resultado vazio (FR-004)

Com a página vazia e `filtro != "todos"`, a view conta quantos pedidos casam o termo no exercício com
`filtro=todos` e mostra:

> Nenhum pedido em "Concluídos" para "1234". **3 pedidos em outras situações** — [Ver em Todos](?q=1234&exercicio=2026&filtro=todos)

Sem nenhum em Todos: "Nenhum pedido encontrado para "1234" em 2026." e, se o exercício não é `todos`, o
link "Procurar em todos os exercícios".

Com a página não vazia, o controle de filtros (segmentado, como o do painel) já leva o termo e o
exercício: "Todos" está a um clique.

## Colunas

| Coluna | Conteúdo |
|---|---|
| Pedido | `00514/26` em mono; com `exercicio=todos`, o rótulo já traz o ano |
| Fornecedor | como hoje |
| Situação | o rótulo da situação e, abaixo, em texto secundário, a origem: "posição do SCPI de dd/mm" ou "deduzida pelos recebimentos"; as indicações "Travado", "Recebimento aberto" e "Outro exercício" como selos com texto |
| Última entrega | a maior data entre os recebimentos `LANCADO` (`data_recebimento`) e as requisições externas ligadas (`DATAE`), inclusive as ambíguas por item; sem nenhuma, "Sem entrega identificada" |
| Ação | Abrir |

A ordem continua `-ano, -numero`.
