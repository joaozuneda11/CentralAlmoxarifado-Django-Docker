# Contrato: linha do tempo do pedido (PR 2)

Seção "Linha do tempo" no fim de `compras:pedido` e a rota nova `compras:pedido_historico`.

## Eventos

Cada fonte vira `historico.Evento(data, hora | None, tipo, id, texto, detalhe, link)`. Os textos:

| Tipo | Texto |
|---|---|
| `visto` | "Visto pela primeira vez na importação de dd/mm" |
| `legado` | "Visto desde antes de dd/mm" (pedido sem `criado_por`; marca o início da cobertura) |
| `posicao_inicial` | "Posição inicial do item 2: pedido 100, anulado 0, subpedido 0, já entrou 40, saldo 60" (um evento por item, juntando os campos da mesma importação) |
| `mudanca` | "Item 2: já entrou 40 → 100; saldo 60 → 0" (um evento por item e importação) |
| `saiu` / `voltou` | "Saiu da importação" / "Voltou à importação" (modo filtrado: sem causa) |
| `item_ausente` / `item_voltou` | "Item 3 ausente do relatório" / "Item 3 voltou ao relatório" |
| `excluido` | "Excluído do SCPI" (PR 4) |
| `classificacao` | "Situação: Com saldo → Conclusão deduzida"; "Conclusão confirmada pelo SCPI"; "Classificação revista: Conclusão deduzida → Situação final não confirmada" |
| `preparado` | "RC-0042 preparado por Fulano (NF 1234)": a NF da preparação, que é a `nf_anterior` da primeira edição que a trocou (uma linha por recebimento, no banco), senão a de hoje; com uma edição legada (anterior ao histórico) a NF não é conhecida: sai sem ela, com o detalhe "NF da preparação não registrada" |
| `alterado` | "RC-0042 alterado por Fulano (versão 3)", com ": NF 1234 trocada" quando a edição trocou a NF (`AlteracaoRecebimento.nf_anterior`); no legado, "RC-0042: última alteração em dd/mm, anterior ao histórico" (da `AlteracaoRecebimento` `legado=True` que a migration `compras/0011` cria com o `alterado_em` de cada recebimento já alterado e não cancelado, antes que uma edição nova o sobrescreva; no cancelado, o registro legado é `CANCELADO` e vira só o evento `cancelado`, nunca uma edição) |
| `cancelado` | "RC-0042 cancelado: motivo"; no legado, com o `alterado_em` (o cancelamento grava esse campo e é sempre a última alteração) e a marca "registro anterior ao histórico" |
| `tentativa` | "RC-0042 lançado pelo robô, requisição 003588/26" / "em verificação" / "com erro" / "liberado"; a tentativa `LANCADA` de um recebimento com `via=MANUAL` (resolvida pelo `ligar_a_mao`) não gera "lançado pelo robô": mostra só o "em verificação" de antes, e o lançamento é o evento `lancado_manual`; a ligada pelo "É esta" (foto com `informada`) também mostra só o "em verificação", e a resolução é o evento `informado` |
| `informado` | "RC-0042 ligado à requisição 003588/26 por Fulano (a hora da entrada no SCPI não é conhecida)" — da `AlteracaoRecebimento` `INFORMADO` que o "É esta" grava, no instante da resolução |
| `lancado_manual` | "RC-0042 ligado à requisição 003588/26 à mão" — do `Recebimento.lancado_em` com `via=MANUAL`, com ou sem `TentativaEntrada` (o `ligar_a_mao` não cria tentativa); a identidade é o recebimento |
| `conferencia` | "Conferência do RC-0042: Comprovado" (a primeira conclusiva e cada mudança, escolhidas no banco pela janela `LAG` por recebimento, antes do cursor e do limite) |
| `fora` | "Entrada fora do Central: requisição 003601/26, NF 5678" (só a data) |
| `trava` / `destrava` | "Travado: motivo" / "Destravado por Fulano: motivo" |

Nomes de pessoas: só o usuário do Central que fez a ação, como hoje no recebimento.

## Ordem (US3.7)

Do mais recente para o mais antigo, pela chave `(data, so_data, hora, ordem_do_tipo, id)` decrescente:

- `data` é a data local; o evento só com data (`fora`) tem `so_data = 1` (os com hora, 0) e é
  tratado como **do fim do dia**: aparece acima dos eventos com hora do mesmo dia;
- `ordem_do_tipo` é fixa (a ordem da tabela acima, do último para o primeiro), para empates exatos;
- `id` é o identificador do evento: o da linha de origem nos eventos de uma linha só; nos agrupados
  (`posicao_inicial`, `mudanca`), o par `(importacao_id, item_id)`, estável e único por grupo.

A ordem é a mesma em qualquer abertura e em qualquer bloco.

## Blocos (FR-018)

- A página do pedido traz os 100 mais recentes. Com mais, o botão "Ver eventos anteriores" (HTMX,
  `hx-get` para a rota abaixo, `hx-swap` do próprio botão) acrescenta o bloco seguinte.
- `compras:pedido_historico` — `GET /painel/compras/pedidos/<pk>/historico/?antes=<cursor>`, permissão
  `contas.receber_compras` (entra em `REGRAS_POR_ROTA`), devolve `_linha_do_tempo.html` com até 100
  eventos e, se houver mais, o próximo botão.
- O cursor é a chave do último evento mostrado, serializada e assinada (`signing.dumps`); cursor
  inválido é 400.
- Cada fonte é consultada com `LIMIT 101` **eventos** antes do cursor, pelos índices `(pedido, momento, id)`.
  Nos agrupados, o limite vale para os grupos: primeiro os 101 pares `(importacao, item)` distintos
  antes do cursor, depois todas as linhas desses grupos; um evento nunca sai partido entre blocos. Nada
  carrega o histórico inteiro.
- 100 eventos: todos e nenhum botão. 101: 100 e o botão; o bloco seguinte traz 1. Sem perda nem
  repetição (teste com 5.000 sintéticos).

## Cobertura (FR-019)

No topo da seção: "Histórico completo desde dd/mm/aaaa. Antes disso, só os fatos com data
registrada." A data é a do primeiro registro de linha do tempo gravado no banco; sem nenhum, a data da
migration `compras/0011` guardada como constante.
