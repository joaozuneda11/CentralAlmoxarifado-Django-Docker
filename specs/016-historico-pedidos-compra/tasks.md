---

description: "Tarefas da funcionalidade 016: histórico dos pedidos de compra"
---

# Tasks: Histórico dos pedidos de compra

**Input**: documentos de design em `specs/016-historico-pedidos-compra/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [decisoes.md](decisoes.md) (vence a spec),
[research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/),
[quickstart.md](quickstart.md)

**Tests**: **incluídos** (constituição, Princípio V): MariaDB/MySQL, sem navegador, sem SCPI real, sem
CSV real. Escreva o teste antes da implementação e veja-o falhar.

**Organization**: pelas histórias da spec e pela [pilha de PRs do plano](plan.md#entrega-em-prs-empilhados).

| Fase | PR | Branch |
|---|---|---|
| 1. Setup | PR 0 | `claude/project-thread-e9ymp2` |
| 2. Foundational | PR 1 | `claude/project-thread-e9ymp2` (recriada de `develop`) |
| 3. US1 e 4. US2 | PR 1 | idem |
| 5. US3 | PR 2 | `claude/historico-2-linha-do-tempo` |
| 6. US5 (esboço) | PR 3 | `claude/historico-3-fora-e-marca` |
| 7. US4 (esboço, só depois de P6) | PR 4 | `claude/historico-4-modo-completo` |
| 8. Polish | em cada PR | — |

## Format: `[ID] [P?] [Story] Descrição com caminho de arquivo`

- **[P]**: pode rodar em paralelo (arquivos diferentes, sem dependência de tarefa incompleta).
- **[Story]**: a história da spec. Setup, Foundational e Polish não têm.
- **Comandos**: `uv run pytest <arquivo>`; `uv run ruff check . && uv run ruff format --check .`;
  `uv run python manage.py makemigrations --check --dry-run`. Só o banco de desenvolvimento.

## Regras gerais

- Código Python: Serena antes, quando disponível (`CLAUDE.md`); senão, ferramentas nativas e o aviso.
- Migrations sempre novas: `compras/0009` e `compras/0010` (PR 1, um índice em cada: o DDL do MySQL/MariaDB não é transacional), `compras/0011` (PR 2), `compras/0012` (PR 3).
- **SC-006**: o filtro padrão e a decisão de Com saldo não mudam. `regras.disponibilidade`,
  `consultas.saldos_do_pedido` e `consultas.estado_do_pedido` só são chamados, nunca alterados no
  comportamento.
- **Princípio III**: nada muda em `scpi/lancamento_entradas.py`, `scpi/lancador_entradas.py`,
  `scpi/lancamento.py` nem `conciliacao/`.
- UI: skills `design-tonal` (com `docs/DESIGN.md`), `ui-ux-pro-max` e `frontend-design`; situação sempre
  em texto; NF, códigos e números em `.mono`.

---

## Phase 1: Setup (PR 0)

- [x] T001 Desenho em `docs/superpowers/specs/2026-12-11-historico-pedidos-compra-design.md`
- [x] T002 Spec, decisões P1–P7 e checklist em `specs/016-historico-pedidos-compra/`
- [x] T003 Plano, pesquisa, modelo, contratos, quickstart e estas tarefas em `specs/016-historico-pedidos-compra/`
- [x] T004 Abrir o PR 0 (`claude/project-thread-e9ymp2` → `develop`) com a documentação, para revisão do usuário

---

## Phase 2: Foundational (PR 1, bloqueia US1 e US2)

**Purpose**: a regra pura da situação e as fotos que a lista e o pedido usam.

- [x] T005 [P] Testes por tabela de `situacao_filtrada` (P2 inteira: ausente, só `Q`, sem aberto, sem subpedido, soma por item igual a `QTD − QTDANU`, entrega positiva; excesso, `T`, misto e falta de dados dão `nao_confirmada`; presente com saldo dá `com_saldo` com os subestados de hoje) em `tests/test_compras_situacao.py`
- [x] T006 [P] Testes por tabela de `situacao_completa` (as 8 regras na ordem, misto com sufixo, outro exercício como indicação) em `tests/test_compras_situacao.py`
- [x] T007 `FotoItem`, `FotoPedido`, `Situacao`, `situacao_filtrada`, `situacao_completa` e `ROTULOS` em `compras/situacao.py` (puro, sem ORM; data-model "Situação")
- [x] T008 `consultas.fotos_dos_pedidos(ids, agora)` com poucas consultas (itens, somas de `ItemRecebimento` de `LANCADO` por `item_id`, abertos, travas, última importação) e `consultas.modo_do_exercicio(exercicio)` (sempre `filtrado` até o PR 4, R12) em `compras/consultas.py`
- [x] T009 `consultas.estados_dos_pedidos` passa a usar as fotos sem mudar o resultado; antes da troca, fixar num teste o resultado esperado de cada subestado (`disponivel`, `travado`, `precisa_conferencia`, sem item disponível) com a implementação atual, e manter o teste verde depois, em `tests/test_compras_lista.py`. **Feito no PR 1 só o teste que fixa o resultado**: a troca ficou de fora, porque a foto não leva a reserva que decide "precisa de conferência" e trocar não traria ganho; `estados_dos_pedidos` segue como estava
- [x] T010 Índices em `Recebimento.nf` e `RequisicaoEntradaOficial.nf` (`Meta.indexes`) e as migrations `compras/0009_indices_nf.py` e `compras/0010_indice_nf_entrada.py` (um índice em cada)

**Checkpoint**: `pytest tests/test_compras_situacao.py tests/test_compras_lista.py` verde; `makemigrations --check` limpo.

---

## Phase 3: User Story 1 - Achar e abrir um pedido já concluído (P1, PR 1) 🎯 MVP

**Goal**: a lista com filtros por situação, exercício, busca por NF, contagem do vazio e Última entrega ([contracts/lista.md](contracts/lista.md)).

**Independent Test**: no modo filtrado, um pedido que saiu da última importação, com recebimentos lançados cobrindo cada item, aparece em "Concluídos" com "deduzida pelos recebimentos" e é achado pela NF de um dos seus recebimentos.

### Testes

No mesmo arquivo, `tests/test_compras_lista.py`: escreva em sequência.

- [x] T011 [US1] Filtro padrão igual ao de hoje (SC-006) e US1.2 em `tests/test_compras_lista.py`
- [x] T012 [US1] Filtros `concluidos`, `anulados` (vazio com o aviso no modo filtrado), `outras` e `todos`; `aberto` e `travados` em qualquer situação (US1.1, US1.9, US1.11) em `tests/test_compras_lista.py`
- [x] T013 [US1] Concordância (inclusive Todos com pedidos com saldo): a pré-seleção em SQL nunca descarta um pedido que a regra pura põe no filtro (R2), com cenários de cada situação, em `tests/test_compras_lista.py`
- [x] T014 [US1] Busca por NF: `001234` e `1234` casam, `12345` não; recebimento cancelado casa; entrada de fora casa, sem NF não; mesma NF em dois fornecedores dá dois pedidos, uma vez cada (US1.3–US1.5) em `tests/test_compras_lista.py`
- [x] T015 [US1] Exercício: padrão o corrente, `todos` com o mesmo número em dois anos, valor inválido volta ao corrente; `compras:receber` recusa pedido de exercício anterior (US1.7, US1.8, FR-013) em `tests/test_compras_lista.py`
- [x] T016 [US1] Resultado vazio com a contagem e o link com `q`, `exercicio` e `filtro=todos`; sem nenhum em Todos, o link "Procurar em todos os exercícios" (US1.6, FR-004) em `tests/test_compras_lista.py`
- [x] T017 [US1] Última entrega: maior data entre `LANCADO` e externas (inclusive ambíguas), "Sem entrega identificada" (US1.10) em `tests/test_compras_lista.py`

### Implementação

- [x] T018 [US1] `_busca` com a NF (R4, `Exists` em `Recebimento` e em `RequisicaoEntradaOficial` via `EntradaForaDoCentral`) em `compras/views.py`
- [x] T019 [US1] Filtros de R3 e o parâmetro `exercicio` (R5) na view `pedidos`: SQL para `""`, `aberto` e `travados`; pré-seleção + `fotos_dos_pedidos` + filtro em Python antes do `Paginator` para os demais, em `compras/views.py` e `compras/consultas.py` (`FILTROS`, `preselecao`)
- [x] T020 [US1] Contagem do vazio e o link "Ver em Todos" (R6) em `compras/views.py`
- [x] T021 [US1] `consultas.ultima_entrega(ids)` numa consulta por fonte em `compras/consultas.py`
- [x] T022 [US1] Template da lista: controle segmentado dos filtros (como o do painel), seletor de exercício, rótulo da busca com "ou NF", colunas Situação (rótulo, origem, selos de indicação) e Última entrega, aviso do vazio, em `compras/templates/compras/pedidos.html` e `compras/templates/compras/_estado.html`

**Checkpoint**: US1 inteira pela lista; passos 1 da [quickstart](quickstart.md#1-modo-filtrado-lista-pr-1).

---

## Phase 4: User Story 2 - Ver o que foi pedido, o que entrou e o estoque de hoje (P1, PR 1)

**Goal**: a página do pedido de [contracts/pedido.md](contracts/pedido.md).

**Independent Test**: um pedido com dois recebimentos lançados, um cancelado e uma entrada de fora mostra três entregas e, por item, o recebido e o estoque atual.

### Testes

- [x] T023 [P] [US2] Testes puros de `entregas.py`: soma do Central só de `LANCADO`; externa atribuível só com o código num item; ambígua com candidatos e sem mudar a última entrada; diferença por item, só por código quando ambígua e as unidades dos itens e da externa são conhecidas e iguais, nenhuma quando diferem ou a externa não tem unidade; entregas acima do "Já entrou" sinalizadas; ordem com desempate (US2.1–US2.8, US2.11) em `tests/test_compras_entregas.py`
- [x] T024 [P] [US2] Estoque pelo de/para: canônico visível com posição (mesmo com original oculto), canônico oculto ou sem posição → indisponível, sem par, zero com posição (US2.9, US2.10) em `tests/test_compras_pedido_historico.py`
- [x] T025 [P] [US2] Página: abre em qualquer situação e exercício, item ausente com a última posição, itens `T` com os valores do SCPI, botão de receber só onde a spec 014 oferece (FR-007, FR-013) em `tests/test_compras_pedido_historico.py`

### Implementação

- [x] T026 [US2] `Entrega`, `ResumoItem`, `DiferencaCodigo` e `montar(itens, recebimentos, externas)` em `compras/entregas.py` (puro, R8)
- [x] T027 [US2] `consultas.entregas_do_pedido(pedido)` (recebimentos `LANCADO` com itens; `EntradaForaDoCentral` com a requisição e os itens) e `consultas.estoque_dos_itens(codigos)` com `catalogo.depara.resolver_canonicos` e `Material.estoque_em` (R7) em `compras/consultas.py`
- [x] T028 [US2] View `pedido` com as linhas de FR-007 (situação, resumo por item, estoque) em `compras/views.py`
- [x] T029 [US2] Tabela de itens nova, quadro Entregas e diferenças em `compras/templates/compras/pedido.html` e no novo `compras/templates/compras/_entregas.html`

**Checkpoint**: passo 2 da [quickstart](quickstart.md#2-página-do-pedido-pr-1). Medição de P7 (com T052 e T053) das três operações da lista e da abertura do pedido (quickstart, seção 4) registrada no PR 1.

---

## Phase 5: User Story 3 - Linha do tempo do pedido (P2, PR 2)

**Goal**: os registros desde a implantação e a seção Linha do tempo ([contracts/linha-do-tempo.md](contracts/linha-do-tempo.md), [contracts/importacao.md](contracts/importacao.md)).

**Independent Test**: um pedido com recebimento lançado, uma trava destravada e duas importações que mudaram o "Já entrou" mostra esses eventos em ordem.

### Testes

- [x] T030 [P] [US3] Importação: posição inicial uma vez por item; mudança por campo com antes e depois; mesma importação repetida sem evento; corte de 20% e leitura inválida sem nenhum registro; saída e volta do pedido e do item; `criado_por` (US3.1–US3.3) em `tests/test_compras_registros.py`
- [x] T031 [P] [US3] Classificação: `INICIAL` na primeira e em cada pedido novo de importação posterior; `MUDOU` de Com saldo para Conclusão deduzida e de volta (US1.11); nada quando não muda (US3.5); num pedido ausente, "É esta", liberar, cancelar e `ligar_a_mao` reclassificam na hora com o `recebimento` preenchido (também no pedido legado sem classificação, que ganha a `INICIAL` de antes e a `MUDOU` de depois), e o robô de entradas não grava classificação (FR-015) em `tests/test_compras_registros.py`
- [x] T032 [P] [US3] `AlteracaoRecebimento` em duas edições e no cancelamento comum e no do `resolver_recebimento`; o reenvio igual não grava duas vezes (US3.4) em `tests/test_compras_registros.py`
- [x] T033 [P] [US3] Testes puros de `historico.py`: chave de ordem com evento só com data no topo do dia, empates por `ordem_do_tipo` e `id`, 100 sem botão, 101 com bloco de 1, 5.000 sem perda nem repetição (US3.7, US3.8) em `tests/test_compras_linha_do_tempo.py`
- [x] T034 [P] [US3] Rota `compras:pedido_historico`: com e sem a permissão (FR-028), cursor assinado, cursor inválido 400, pedido legado com o início da cobertura (US3.6, FR-019) em `tests/test_compras_linha_do_tempo.py`
- [x] T054 [P] [US3] Cada fonte da tabela "Fontes dos eventos" aparece na linha do tempo com o texto do contrato: visto, posição inicial, mudança, saiu/voltou, item ausente, classificação, preparado, alterado, cancelado, tentativa (lançado, em verificação, erro, liberado), conferência, entrada de fora, trava e destrava, e o ligado à mão, com e sem tentativa, nunca atribuído ao robô (FR-016); o evento agrupado nunca sai partido entre blocos em `tests/test_compras_linha_do_tempo.py`
- [x] T055 [P] [US3] Recebimento legado: a `AlteracaoRecebimento` `legado=True` da migration preserva o `alterado_em` mesmo depois de uma edição nova; cancelado com o `alterado_em` vira só o evento de cancelamento, nunca uma edição; sem eventos inventados (FR-019) em `tests/test_compras_linha_do_tempo.py`
- [ ] T056 [US3] (Não necessária no PR 2: a importação sintética de 3.000 pedidos e 12.000 itens subiu 3,6 s na primeira e nada na seguinte.) Só se a medição da importação (quickstart, seção 4) passar de 1 minuto: `classificacao.registrar` calcula só os pedidos que a importação criou, tocou, marcou ausentes ou fez voltar, os sem classificação e, numa mudança de modo do exercício (PR 4), todos os do exercício; teste que a seleção reduzida e a completa gravam o mesmo, em `compras/classificacao.py` e `tests/test_compras_registros.py`

### Implementação

- [x] T035 [US3] Modelos `MudancaItemPedido`, `TransicaoPedido` (com o `EXCLUIDO` já nos `choices`), `ClassificacaoPedido` (FK `importacao` ou `recebimento`, `CheckConstraint`), `AlteracaoRecebimento` e `PedidoCompra.criado_por` (data-model) e a migration `compras/0011_linha_do_tempo.py` (com o passo de dados que cria a `AlteracaoRecebimento` `legado=True`, `autor` nulo, de cada recebimento com `alterado_em`: `CANCELADO` para o recebimento cancelado, `ALTERADO` para os demais); admin só leitura em `compras/models.py` e `compras/admin.py`
- [x] T036 [US3] Gravação das mudanças, transições e `criado_por` na importação, na transação de `scpi.execucao.executar` em `compras/importacao.py`
- [x] T037 [US3] `compras/classificacao.py` (`registrar(exercicio, importacao)`, `garantir_inicial(pedido)` e `registrar_pedido(pedido, recebimento)`, R10) chamado no fim da importação aceita
- [x] T038 [US3] `AlteracaoRecebimento` em `editar_recebimento`, `cancelar_recebimento` e `resolver_recebimento` (`cancelar`); `garantir_inicial` antes da mudança e `registrar_pedido` depois, em `resolver_recebimento`, `cancelar_recebimento` e `ligar_a_mao`, com o pedido travado, em `compras/servicos.py`
- [x] T039 [US3] `Evento`, `chave`, `cortar` e cursor em `compras/historico.py` (puro, R11); `consultas.eventos_do_pedido(pedido, antes=None)` com `LIMIT 101` por fonte em `compras/consultas.py`
- [x] T040 [US3] Rota `compras:pedido_historico` em `compras/urls.py` e `compras/views.py`; a regra em `contas/acesso.py` (`REGRAS_POR_ROTA`)
- [x] T041 [US3] Seção Linha do tempo e o bloco HTMX em `compras/templates/compras/pedido.html` e no novo `compras/templates/compras/_linha_do_tempo.html`

**Checkpoint**: passo 3 da [quickstart](quickstart.md#3-linha-do-tempo-pr-2); medição de P7 das duas operações da linha do tempo registrada no PR 2.

---

## Phase 6: User Story 5 - Entrada de fora num pedido zerado (P3, PR 3) — esboço

Detalhado e entregue depois do PR 2 ([contracts/importacao.md](contracts/importacao.md#pr-3--esboço), R13, R14). A revisita pega as requisições dos pedidos que a importação criou (`criado_por`, do PR 2), pela extração mais recente que ainda as tem; a posição de um CSV (`de_arquivo`) não serve a D5.

- [x] T042 [US5] Testes de D5 (presente e zerado, todos os itens presentes, sem aberto → sem reserva nem trava; item ausente impede D5 → reserva e trava como na spec 014 (FR-024); trava aberta intacta; posição aceita mais recente no instante) e da revisita (pendente vira entrada uma vez só) em `tests/test_compras_fora_do_central.py`
- [x] T043 [US5] `EntradaForaDoCentral.sem_reserva`, `ImportacaoPedidos` e a migration `compras/0012`
- [x] T044 [US5] D5 em `compras/conciliacao.py` (`_entrada_de_fora`) e a reserva ignorando `sem_reserva` em `compras/consultas.py`
- [x] T045 [US5] `revisitar_pendentes(exercicio)` chamado depois da importação aceita, sob a trava da conciliação de entradas

---

## Phase 7: User Story 4 - Pedido com os números finais do SCPI (P2, PR 4) — esboço, só depois de P6

Só começa com os dois registros de P6 ([quickstart](quickstart.md#5-aprovação-do-0713-sem-filtro-p6-antes-do-pr-4)). Se P6 falhar, esta fase não acontece.

- [ ] T046 [US4] `baixar_pedidos_compra(com_saldo=False)` em `scpi/relatorios.py` (exercitado só à mão, `--dry-run` não se aplica)
- [ ] T047 [US4] `completa=True` na extração automática; o corte de F12 sem contar pedido ou item que volta (FR-022) e a fonte nunca o 01.08.03 nem gravação no SCPI (FR-023); `TransicaoPedido.EXCLUIDO` pela prova de exclusão; `modo_do_exercicio` passa a `completo`
- [ ] T048 [US4] Classificação `CONFIRMADA` e `REVISTA` e testes da US4 (12 cenários) e SC-003

---

## Phase 8: Polish (em cada PR)

- [x] T049 [P] `CLAUDE.md`: o parágrafo de compras ganha a situação calculada, os filtros, a busca por NF e (PR 2) a linha do tempo e os registros só de inserção
- [ ] T050 [P] Revisão visual com `scripts/capturar_telas.py` da lista e do pedido (fora da suíte)
- [ ] T051 Portões completos (`pytest`, `ruff`, `makemigrations --check`) e a medição de P7 descrita no PR
- [x] T052 [P] `scripts/carga_historico.py` (PR 1, completado no PR 2): gera numa cópia de desenvolvimento o volume do fim do exercício, NFs repetidas entre fornecedores e um pedido com 5.000 eventos sintéticos; recusa rodar com `DEBUG=0`
- [x] T053 [P] `scripts/medir_compras.py` (PR 1): sessão autenticada, aquecimento, 5 clientes, ≥ 100 respostas por operação, p50/p95/máximo e a conferência de que nenhum pedido ou evento se perde ou repete (SC-007)

---

## Dependencies & Execution Order

- **Setup (Fase 1)** → **Foundational (Fase 2)** → **US1** e **US2** (podem andar em paralelo depois de T007–T009; as duas mexem em `compras/views.py`, então as tarefas de view são em sequência) → PR 1.
- **US3 (PR 2)** depende do PR 1 (usa `situacao.py` e as fotos na classificação).
- **US5 (PR 3)** depende do PR 2 (eventos de entrada de fora na linha do tempo).
- **US4 (PR 4)** depende do PR 3 e do registro de P6.

### Parallel Opportunities

- T005 e T006; T023–T025; T030–T034, T054 e T055 (arquivos de teste diferentes por grupo); T052 e T053.
- T026 (puro) em paralelo com T018–T021.

## Implementation Strategy

**MVP**: Fases 1–3 (o pedido concluído volta a aparecer e é achado pela NF). A US2 completa o PR 1. O PR 2
só começa depois do merge do PR 1 pelo usuário.
