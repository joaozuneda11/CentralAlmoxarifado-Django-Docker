# Research: Histórico dos pedidos de compra (spec 016)

Decisões técnicas do plano. As decisões de produto são D1–D5 (spec) e P1–P7 ([decisoes.md](decisoes.md));
aqui só o *como*. Marca **(PR n)** diz em que PR a decisão vale.

## R1. Situação calculada num módulo puro, com uma consulta por lista (PR 1)

**Decisão**: `compras/situacao.py` (puro, sem ORM) recebe uma "foto" do pedido (itens com controle,
quantidade, anulado, subpedido, já entrou, saldo, presença; somas dos recebimentos lançados por item;
recebimento aberto; travas; exercício; se a última importação foi completa) e devolve
`Situacao(codigo, rotulo, origem, data_origem, sufixo_misto)`. A matriz de P1 e a regra de P2 são duas
funções, `situacao_completa` e `situacao_filtrada`, chamadas conforme o modo. `consultas.fotos_dos_pedidos(ids)`
monta as fotos em poucas consultas (itens, somas de `ItemRecebimento` de recebimentos `LANCADO` agrupadas
por `item_id`, recebimentos abertos, travas), como o `estados_dos_pedidos` de hoje, que passa a usá-la.

**Motivo**: a constituição (Princípio I) quer a regra pura e testada por tabela; a lista, a página e a
linha do tempo usam a mesma função (FR-005, FR-014).

**Alternativas**: guardar a situação numa coluna (proibido: "calculada, nunca guardada"); repetir a regra
em SQL para filtrar (ver R2).

## R2. Filtro por situação: pré-seleção em SQL, decisão em Python (PR 1)

**Decisão**: os filtros cuja condição é barata continuam em SQL (Com saldo = a consulta de hoje; Com
recebimento aberto; Travados). Para Concluídos, Anulados ou excluídos, Outras e Todos, o SQL pré-seleciona
os candidatos (para Concluídos, Anulados ou excluídos e Outras: ausentes, ou presentes sem item `Q` **presente** com
saldo (o item ausente guarda o último saldo e não conta); para **Todos**: todos os pedidos do exercício e do termo, inclusive os com saldo), a página calcula a situação de **todos os
candidatos do exercício** com `fotos_dos_pedidos` e filtra em Python antes de paginar. Um teste confere
que a pré-seleção nunca descarta um pedido que a regra pura classificaria no filtro.

**Motivo**: a regra de P2 é "para cada item, soma igual a QTD − QTDANU", com exceções; repeti-la em SQL
duplicaria a regra. O volume é pequeno (cerca de 700 pedidos ativos e alguns milhares por exercício):
calcular alguns milhares de fotos cabe nos 2 s de P7. A medição de P7 decide; se não couber, a saída é um
`Exists` em SQL que repete a regra, com o teste de concordância do painel de pedidos (`consultas.py` ↔
`regras.situacao_*`).

**Alternativas**: tudo em SQL desde já (mais código, mesma regra duas vezes, sem medição que o justifique).

## R3. Filtros e onde cada situação aparece (PR 1)

**Decisão** (FR-001 deixou ao plano): Com saldo (padrão), Com recebimento aberto, Travados,
Concluídos (Concluído e Conclusão deduzida), Anulados ou excluídos (Anulado e Excluído do SCPI),
**Outras situações finais** (Saldo encerrado com subpedido, Controle por valor e Situação final não
confirmada) e Todos. No modo filtrado, "Anulados ou excluídos" fica vazio e diz por quê ("só no modo
completo").

**Motivo**: "Situação final não confirmada" é o caso mais comum no modo filtrado; deixá-la só em "Todos"
a esconderia.

## R4. Busca por NF (PR 1)

**Decisão**: o termo que for só dígitos (depois de tirar espaços) também casa `Recebimento.nf` (qualquer
estado) e `RequisicaoEntradaOficial.nf` das requisições ligadas a uma `EntradaForaDoCentral` do pedido,
por **igualdade** depois de `lstrip("0")` nos dois lados. O `Recebimento.nf` já é guardado sem zeros;
`RequisicaoEntradaOficial.nf` também (o `DOCUM` perde os zeros na leitura, spec 014). Índices novos em
`Recebimento.nf` e `RequisicaoEntradaOficial.nf`. A união vai por `Exists`, e o `distinct()` de hoje
continua garantindo um pedido por linha.

**Motivo**: P4 (todos os estados, igualdade, NF vazia não casa).

## R5. Exercício e "Todos os exercícios" (PR 1)

**Decisão**: parâmetro `exercicio` na lista: o ano (padrão, o corrente) ou `todos`. As opções vêm de
`PedidoCompra.objects.values_list("exercicio").distinct()`. A coluna Pedido mostra o exercício quando o
filtro é `todos`. A recusa de recebimento em exercício anterior já existe no servidor
(`regras.disponibilidade` e `servicos.preparar_recebimento`); teste novo a confirma pela rota.

## R6. Contagem do resultado vazio e "um clique em Todos" (PR 1)

**Decisão**: com resultado vazio, a view repete a busca com `filtro=todos` e conta (`count()` da
pré-seleção + cálculo, R2); o aviso traz um link com a mesma query, `filtro=todos`. Quando o filtro atual
acha algo, o seletor de filtros (que já é um formulário GET com o termo) basta: um clique em "Todos"
reenvia termo e exercício (SC-002).

## R7. Estoque pelo de/para (PR 1)

**Decisão**: `consultas.estoque_dos_itens(codigos)` resolve o canônico por `catalogo.depara.resolver_canonicos`
sobre os pares atuais e devolve, por código comprado, `(codigo_consultado, estoque | None, estoque_em)`
segundo P4: canônico cadastrado, visível e com `estoque_em` → saldo; senão "Estoque indisponível"; sem
par, o próprio código. "Posição conhecida" = `Material.estoque_em` não nulo.

**Motivo**: P4; `Material.estoque_em` é a data da atualização que a tela precisa (FR-009).

## R8. Entregas e atribuição por item (PR 1)

**Decisão**: `compras/entregas.py` (puro) recebe os recebimentos lançados (com itens por `item_id`) e as
entradas de fora (itens por código, data `DATAE` e NF da requisição ligada) e devolve:
- as linhas de Entregas (uma por recebimento, uma por requisição externa; a externa com código em mais
  de um item traz "Item do pedido não identificado" e os números dos candidatos);
- por item: recebido pelo Central, última entrada atribuível;
- a diferença para o SCPI: por item quando não há ambiguidade no código; senão, só no total do código e
  unidade (se as unidades dos itens forem iguais e a da entrada externa, conhecida e igual a elas; senão,
  nenhuma diferença para o código), e nenhuma diferença individual.

Ordem de Entregas (FR-010): data de entrada decrescente; desempate pela origem (Central antes de fora) e
pelo rótulo/número. A externa usa a `DATAE`; a do Central, a `data_recebimento`.

**Motivo**: P4 (sem rateio, sem diferença falsa); pureza para testar os casos de código repetido.

## R9. Registros novos da linha do tempo (PR 2)

**Decisão**: quatro modelos em `compras`, só de inserção (sem update nem delete no código; admin só
leitura):
- `MudancaItemPedido`: gravada pela `compras.importacao` na mesma transação, comparando os cinco campos
  do item antes e depois. A primeira vez que um item é visto depois da implantação grava a **posição
  inicial** (`antes` nulo, um registro por campo). Sem mudança, nada.
- `TransicaoPedido`: saiu, voltou, item ausente, item voltou, excluído (PR 4). Gravada pela importação.
- `ClassificacaoPedido`: ver R10.
- `AlteracaoRecebimento`: gravada por `servicos.editar_recebimento`, `cancelar_recebimento` e pela ação
  `cancelar` de `resolver_recebimento`, na transação deles, com versão, autor, motivo.

`PedidoCompra.criado_por` (FK nula para `Importacao`) passa a ser preenchido na criação. Nos pedidos
legados fica nulo, e a tela mostra "visto desde antes de dd/mm" com a data da migration (guardada como
constante da implantação: a data da primeira `MudancaItemPedido`, ou da migration se não houver).

**Motivo**: F10 (o recebimento só guarda a última alteração), B5, FR-017. A importação já roda numa
transação (`scpi.execucao.executar`), e a importação rejeitada não grava nada (FR-017).

**Alternativas**: auditoria genérica (django-simple-history): dependência nova, grava tudo, contra o
Princípio VI e sem o "posição inicial".

## R10. Quando a classificação é gravada (PR 2)

**Decisão**: a classificação é gravada em dois pontos, sempre na transação da operação que a causa
(FR-015):
- depois de cada importação de pedidos **aceita**, ainda na transação dela,
`compras.classificacao.registrar(exercicio, importacao)` calcula a situação de todos os pedidos do
exercício (R1) e compara com a última `ClassificacaoPedido` de cada um; grava só as diferentes, com
anterior, nova, origem e importação. "Conclusão confirmada pelo SCPI" e "Classificação revista" são
casos dessa comparação (de `deduzida` para uma situação da posição completa). Na primeira execução,
grava a classificação de todos como ponto de partida (marcada como inicial, sem "anterior").

- depois de cada operação de `compras/servicos.py` que muda um recebimento de um pedido **ausente** da
  importação: `resolver_recebimento` (`e_esta`, `liberar`, `cancelar`), `cancelar_recebimento` e
  `ligar_a_mao`. Elas chamam `compras.classificacao.registrar_pedido(pedido, recebimento)` com o pedido
  já travado (`select_for_update`), que compara e grava uma linha só se a situação mudou, com a FK
  `recebimento` preenchida. Antes de alterar o recebimento, a mesma operação chama
  `classificacao.garantir_inicial(pedido)`: o pedido sem nenhuma classificação recebe a `INICIAL` com a
  situação de antes da alteração, para a comparação de depois ter a anterior.

O robô de entradas (`scpi/lancamento_entradas.py`, Princípio III) não muda: ele só lança em pedido
presente na importação, e o pedido presente com item disponível é Com saldo antes e depois do lançamento;
a mudança de posição só chega com a importação seguinte, que classifica. A conciliação também não grava
classificação: a entrada de fora não entra na regra de P2.

**Motivo**: FR-015 inteira (importação **ou** recebimento), sem tocar no robô, sempre pela porta única
(Princípio II).

**Alternativas**: só na importação, com até um dia de atraso: descartada, contraria a FR-015.

## R11. Montagem e paginação da linha do tempo (PR 2)

**Decisão**: `compras/historico.py` (puro) junta eventos de todas as fontes numa lista ordenada pela chave
`(data, so_data, hora, ordem_do_tipo, id)` decrescente: o evento só com data (`DATAE`) tem `so_data = 1`
e é tratado como do fim do dia, então aparece **acima** dos eventos com hora do mesmo dia na leitura de
cima para baixo; `ordem_do_tipo` é fixa. A consulta pede a cada fonte no máximo 101 eventos antes do cursor (keyset pela mesma chave),
junta, corta em 100 e devolve o cursor do último. "Ver eventos anteriores" pede a rota nova
`compras:pedido_historico` (`GET`, HTMX, `?antes=<cursor>`), que entra em `REGRAS_POR_ROTA` com
`receber_compras`. Índices por `(pedido, momento)` em cada registro novo.

**Motivo**: FR-018 e P7 (5.000 eventos, primeira abertura e bloco seguinte em 2 s); nunca carregar tudo.

## R12. Modo de operação (PR 1, completado no PR 4)

**Decisão**: o modo vem da última importação aceita do exercício: completa (R13) → modo completo;
senão, filtrado. Até o PR 4, toda importação é filtrada. Sem configuração manual: a ativação é o PR 4
trocar a fonte, depois de P6.

## R13. Importação completa e prova de exclusão (esboço, PR 3/PR 4)

**Decisão**: `ImportacaoPedidos` (OneToOne com `Importacao`, em `compras`): `filtro` (`com_saldo`,
`todos`), `completa` (verdadeiro só na extração automática homologada com `filtro=todos` e exercício
conhecido; CSV enviado é sempre `False`, P1). "Excluído do SCPI" = presente na importação completa
aceita anterior e ausente na atual (`TransicaoPedido` `EXCLUIDO`). O corte de F12 não muda e conta só
itens antes presentes.

## R14. D5 e a revisita das pendentes (esboço, PR 3)

**Decisão**: em `compras.conciliacao._entrada_de_fora`, antes de criar a reserva e a trava: com o pedido
travado (`select_for_update`), se a última importação aceita do exercício tem o pedido **presente** e **todos os itens
conhecidos presentes** (nenhum com `ausente_desde`) com `saldo_scpi == 0` e nenhum recebimento aberto → `EntradaForaDoCentral` com `sem_reserva=True`
(campo novo) e nenhuma trava; `_reserva_das_entradas_fora_do_central` ignora as `sem_reserva`. Trava já
aberta não muda. A revisita: `compras.conciliacao.revisitar_pendentes(exercicio)` chamada no fim de cada
importação aceita (fora da transação dela, sob a trava da conciliação de entradas), percorre as
`RequisicaoEntradaOficial` ainda retidas, sem ligação, com `pedido_numero` cujo pedido agora existe, e as
passa por `_entrada_de_fora` com a extração de origem, **depois do mesmo filtro do marco** que a conciliação
aplica (`consultas.marco`: a requisição com número até o marco nunca é revisitada, porque já está na base). A limpeza de 60 dias não muda. A requisição é
registrada uma vez (a `EntradaForaDoCentral` já é única por requisição).

**Ponto de atenção**: no modo filtrado a última posição de um pedido zerado quase nunca é "presente e
zerado" (ele sai do relatório), então D5 quase não dispara; é o esperado pela tabela de modos.

## R15. Importação sem filtro (esboço, PR 4)

**Decisão**: `baixar_pedidos_compra(com_saldo=False)` desmarca a caixa; a leitura já aceita
`QTDFALTA = 0`. `ESPERA_GERACAO_PEDIDOS_MS` fica em 5 min (P6.3). Só entra depois do registro de P6.
