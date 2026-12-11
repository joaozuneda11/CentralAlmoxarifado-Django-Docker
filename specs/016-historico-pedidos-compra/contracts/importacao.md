# Contrato: o que a importação de pedidos passa a gravar

## PR 2 — registros da linha do tempo

Dentro da transação de `compras.importacao.importar` (sobre `scpi.execucao.executar`). A importação
que aborta (leitura inválida, corte de 20%, outro exercício) não grava nada disto.

| Momento | Grava |
|---|---|
| pedido criado | `PedidoCompra.criado_por = importacao` |
| item visto pela primeira vez **depois da implantação** (sem nenhuma `MudancaItemPedido`) | uma `MudancaItemPedido` por campo com `antes = NULL` (posição inicial) |
| campo do item mudou (`quantidade`, `anulado`, `pedida`→`subpedido`, `ja_entrou`, `saldo_scpi`→`saldo`) | `MudancaItemPedido(antes, depois)` |
| pedido passou a ausente / voltou | `TransicaoPedido` `SAIU` / `VOLTOU` |
| item passou a ausente / voltou | `TransicaoPedido` `ITEM_AUSENTE` / `ITEM_VOLTOU` com o item, só com o pedido presente nas duas importações (o item que sai ou volta junto com o pedido fica no `SAIU`/`VOLTOU` dele) |
| nada mudou | nada |

`momento` é o início da importação (`Importacao.inicio`). A mesma importação nunca grava duas vezes o
mesmo item e campo (`UniqueConstraint`).

Em seguida, ainda na transação: `compras.classificacao.registrar(exercicio, importacao)`:
- trava os pedidos do exercício (`select_for_update`, pela chave), a mesma trava dos serviços de
  recebimento: nenhum deles classifica um pedido entre o cálculo e a gravação;
- grava com o `momento` da classificação (agora), não o início da importação: um serviço que
  classificou o pedido durante o download fica antes dela na linha do tempo;
- calcula a situação de todos os pedidos do exercício com `situacao.py` (mesmas fotos da lista);
- compara com a última `ClassificacaoPedido` de cada pedido;
- grava só as diferentes (`MUDOU`; `CONFIRMADA` e `REVISTA` quando a anterior é `concluido_deduzido` e o
  exercício está no modo completo, PR 4; no filtrado, a volta a Com saldo é `MUDOU`); grava `INICIAL` para todo pedido que ainda não tem classificação (todos na primeira execução e, depois, cada pedido novo).

## PR 2 — recebimentos

`compras.servicos.editar_recebimento`, `cancelar_recebimento` e a ação `cancelar` de
`resolver_recebimento` gravam `AlteracaoRecebimento` na transação e depois da trava que já fazem.

`resolver_recebimento` (`e_esta`, `liberar`, `cancelar`), `cancelar_recebimento` e `ligar_a_mao` chamam,
logo depois de travar o pedido e antes de mudar o recebimento, `compras.classificacao.garantir_inicial(pedido, recebimento)` (o recebimento é a causa gravada: a `CheckConstraint` exige uma)
(grava `INICIAL` com a situação de antes, se o pedido ainda não tem classificação) e, no fim da transação,
`compras.classificacao.registrar_pedido(pedido, recebimento)`:
recalcula a situação desse pedido e grava `ClassificacaoPedido(tipo=MUDOU, recebimento=...)` só se ela
mudou (na prática, só no pedido ausente da importação). Nada mais muda nesses serviços, e o robô de
entradas não chama a classificação.

## PR 3 — esboço

- toda importação grava `ImportacaoPedidos(filtro, completa)`; até o PR 4, `com_saldo` e `False`;
- o pedido criado pela importação nasce com `revisita_pendente=True`; depois da importação aceita, fora
  da transação dela e sob a trava `almoxarifado:conciliacao_entradas`, `compras.conciliacao.revisitar_pendentes()`
  passa por todo pedido com a marca (desta importação ou de uma anterior cuja revisita falhou ou foi
  interrompida), com o mesmo filtro do marco da conciliação antes de chamar `_entrada_de_fora` (requisição
  até o marco nunca é revisitada), e só tira a marca do pedido cuja revisita concluiu: a falha vira aviso
  da importação e a próxima importação aceita tenta de novo, sem depender do período da diária;
- cada requisição vale pela foto mais recente (extração bem-sucedida, não de arquivo); só depois se vê se
  ela cita o pedido, e o pedido vai explícito a `_entrada_de_fora` (o par ano e número nunca cai noutro
  exercício);
- `_entrada_de_fora` com D5: pedido presente na última posição aceita, todos os itens conhecidos presentes nela (nenhum `ausente_desde`) e com `saldo_scpi == 0`,
  sem recebimento aberto → `EntradaForaDoCentral(sem_reserva=True)` e nenhuma trava; trava aberta não
  muda.

## PR 4 — esboço (só depois de P6)

- `importar_pedidos_compra` sem `--arquivo` baixa o 07.13 sem filtro; `completa=True`;
- pedido presente na completa anterior e ausente nesta → `TransicaoPedido` `EXCLUIDO`;
- o modo do exercício passa a `completo` e `situacao_completa` vale.
