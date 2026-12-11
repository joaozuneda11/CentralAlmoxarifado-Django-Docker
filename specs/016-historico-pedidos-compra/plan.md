# Implementation Plan: Histórico dos pedidos de compra

**Branch**: `016-historico-pedidos-compra` (branch de trabalho: `claude/project-thread-e9ymp2`, base da
pilha) | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md) | **Decisões**: [decisoes.md](decisoes.md)
(vence a spec onde divergirem)

**Input**: Feature specification from `/specs/016-historico-pedidos-compra/spec.md`

## Summary

O pedido de compra deixa de sumir da área Compras quando é atendido. A lista ganha filtros por situação,
o exercício e a busca por NF. O pedido mostra o que foi pedido, o que entrou (pelo Central e de fora) e o
estoque de hoje. Uma linha do tempo diz o que aconteceu e quando.

A situação é **calculada, nunca guardada**, por uma regra pura com dois modos:
- **modo filtrado** (a fonte de hoje, o 07.13 "Apenas com saldo a entregar"): vale do PR 1 até a
  aprovação de P6, ou para sempre se ela não vier;
- **modo completo** (o 07.13 sem filtro): só no PR 4, depois do registro de P6.

O planejamento detalhado cobre a US1, a US2 e a US3 no modo filtrado (PRs 1 e 2). O PR 3 (US5, D5 e a
revisita das pendentes) e o PR 4 (US4) ficam em esboço e são detalhados quando chegar a vez deles.

Decisões técnicas em [research.md](research.md) (R1–R15); modelo em [data-model.md](data-model.md);
contratos em [contracts/](contracts/); roteiro de validação em [quickstart.md](quickstart.md).

## Technical Context

**Language/Version**: Python 3.13 (`>=3.13,<3.14`), Django 6.x

**Primary Dependencies**: Django, HTMX 4.0.0 (vendorizado), Playwright só no PR 4 (o que já existe);
nenhuma dependência nova

**Storage**: MariaDB 11.4 / MySQL 8. Migrations novas e aditivas, nunca regeneradas:
- PR 1: `compras/0009` e `compras/0010` (um índice em cada, em `Recebimento.nf` e `RequisicaoEntradaOficial.nf`);
- PR 2: `compras/0011` (`PedidoCompra.criado_por` e os quatro registros da linha do tempo);
- PR 3: `compras/0012` (`EntradaForaDoCentral.sem_reserva`, `ImportacaoPedidos`);
- PR 4: nenhuma prevista (o `EXCLUIDO` já entra nos `choices` do PR 2).

**Testing**: pytest contra MySQL/MariaDB (`config.settings_test`), sem navegador:
- tabelas de casos para `compras/situacao.py`, `compras/entregas.py` e `compras/historico.py` (puros);
- o teste de concordância da pré-seleção em SQL com a regra pura (R2);
- as importações por CSV sintético (`tests/relacao_pedidos_compra.py`) e os cenários de
  `tests/compras_cenario.py`;
- a medição de P7 é um script fora da suíte (quickstart), nunca um teste.

**Target Platform**: Docker Compose em Windows 10 com Docker Desktop (produção `almoxarifado_prod`)

**Project Type**: aplicação web Django com HTMX (monólito; mudanças em `compras`, `contas/acesso.py` e,
no PR 4, `scpi`)

**Performance Goals** (P7, SC-007): p95 ≤ 2,0 s por operação, com 5 usuários simultâneos e o volume do
fim do exercício:
- lista padrão; busca por NF repetida; busca vazia com a contagem nas outras situações;
- primeira abertura de um pedido com 5.000 eventos (100 mais recentes); bloco seguinte de 100.

**Constraints**:
- **SC-006**: nenhum pedido com saldo muda de situação, de saldo livre ou de oferta de recebimento. O
  filtro padrão e a decisão de Com saldo continuam os de hoje (`regras.disponibilidade` e
  `consultas.estado_do_pedido`).
- O robô de entradas (`scpi/lancamento_entradas.py`, Princípio III) não muda em nenhum PR.
- A importação não grava nada no SCPI; nunca o 01.08.03 (FR-023).
- Os registros novos só recebem inserção; nada é apagado (FR-017, Princípio IV).
- Produção com dados reais: migrations novas; `check --deploy` sem avisos.
- Nenhum teste abre navegador; o CSV real (com nomes) nunca entra no repositório.
- UI com `design-tonal` + `docs/DESIGN.md`, `ui-ux-pro-max` e `frontend-design`; Chrome 79 não se
  aplica (área interna), mas os scripts seguem a regra do projeto.

**Scale/Scope**:
- dados: cerca de 700 pedidos ativos e alguns milhares por exercício; até 5.000 eventos num pedido
  (cenário de P7);
- código: 3 módulos puros novos (`situacao.py`, `entregas.py`, `historico.py`), 1 de gravação
  (`classificacao.py`), 4 modelos novos e 1 rota nova (`compras:pedido_historico`);
- telas: a lista e o pedido de Compras.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Verificado contra a constituição vigente (`.specify/memory/constitution.md`, com a emenda 2.1.0 das
entradas). Nenhuma emenda é necessária.

| Princípio | Verificação | Situação |
|---|---|---|
| I. Regras puras | Situação (matriz de P1 e regra de P2), entregas e atribuição por item, ordem e paginação da linha do tempo ficam em módulos puros, sem ORM, testados por tabela (R1, R8, R11). Quantidades em `Decimal`; códigos por `norm_u`. | Passa |
| II. Uma porta de gravação | Os recebimentos continuam gravados só por `compras/servicos.py`; a `AlteracaoRecebimento` e a reclassificação do pedido entram nas mesmas transações. Os registros da importação são gravados por `compras/importacao.py` dentro da transação de `scpi.execucao.executar`. A classificação (`compras/classificacao.py`) é chamada só pela importação e por `servicos` (R10). Nenhuma view grava. | Passa |
| III. Nunca lançar duas vezes | O robô de entradas e o de saídas não mudam. A classificação não é gravada no lançamento (R10). D5 (PR 3) só deixa de criar reserva e trava num caso estreito e nunca libera um recebimento em verificação. | Passa |
| IV. Dados importados não se perdem | Os registros novos são só de inserção; importação rejeitada não publica nada (mesma transação). O corte de F12 continua. No PR 4, a exclusão só é provada por duas importações completas homologadas; o CSV à mão nunca prova exclusão. | Passa |
| V. Testes no banco real, sem navegador | Tudo por pytest no MariaDB; o 07.13 sem filtro só pelo protocolo de P6, feito à mão. | Passa |
| VI. pt-BR, acessível, sem dependências | Textos em pt-BR; situação sempre em texto com a origem; NF, códigos e números em mono; nenhuma dependência. | Passa |
| Fluxo | Spec e plano antes do código; branch `claude/*` por PR; `CLAUDE.md` atualizado em cada PR que muda o que ele descreve; portões em cada PR. | Passa |

Sem exceções.

**Reverificação depois da Fase 1**:
- O modelo não muda o sentido de nenhum campo existente; os quatro registros são só de inserção e têm
  admin só de leitura.
- A rota nova entra em `REGRAS_POR_ROTA` com `receber_compras` (`tests/test_papeis_acesso.py` a cobra).
- A lista padrão usa a mesma consulta de hoje; um teste compara as linhas do filtro padrão antes e depois
  (SC-006).
- A classificação roda na transação da importação, então a importação que aborta (corte de 20%, leitura
  inválida) não grava classificação nem mudança.

O desenho continua passando.

## Project Structure

### Documentation (this feature)

```text
specs/016-historico-pedidos-compra/
├── spec.md
├── decisoes.md          # P1–P7, texto do usuário (vence a spec)
├── plan.md              # este arquivo
├── research.md          # R1–R15
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── lista.md             # filtros, exercício, busca por NF, vazio, Última entrega
│   ├── pedido.md            # itens, Entregas, estoque, diferenças
│   ├── linha-do-tempo.md    # eventos, ordem, paginação, rota pedido_historico
│   └── importacao.md        # registros da importação, classificação; esboço de PR 3 e PR 4
├── checklists/requirements.md
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
compras/
├── situacao.py          # novo, puro: FotoPedido → Situacao (situacao_filtrada, situacao_completa)
├── entregas.py          # novo, puro: Entregas, ResumoItem, DiferencaCodigo
├── historico.py         # novo, puro: Evento, ordenar, cortar em blocos, cursor
├── classificacao.py     # novo (PR 2): registrar(exercicio, importacao), registrar_pedido(pedido, recebimento)
├── consultas.py         # + fotos_dos_pedidos, estoque_dos_itens, entregas_do_pedido,
│                        #   ultima_entrega, eventos_do_pedido, modo_do_exercicio, filtros da lista
├── importacao.py        # + MudancaItemPedido, TransicaoPedido, criado_por (PR 2)
├── servicos.py          # + AlteracaoRecebimento em editar, cancelar e resolver (PR 2)
├── conciliacao.py       # PR 3: D5 (sem_reserva), revisitar_pendentes
├── models.py            # índices nf (PR 1); 4 registros e criado_por (PR 2); PR 3
├── views.py, urls.py    # lista e pedido; pedido_historico (PR 2)
├── admin.py             # os registros novos, só leitura
└── templates/compras/
    ├── pedidos.html         # filtros em segmentos, exercício, colunas Situação e Última entrega
    ├── pedido.html          # tabela de itens nova, Entregas, linha do tempo
    ├── _entregas.html       # novo
    └── _linha_do_tempo.html # novo (o bloco que a rota pedido_historico devolve)

contas/acesso.py         # compras:pedido_historico em REGRAS_POR_ROTA (PR 2)
scpi/relatorios.py       # PR 4: baixar_pedidos_compra(com_saldo=False)
CLAUDE.md                # o parágrafo de compras ganha o histórico

tests/
├── test_compras_situacao.py      # tabela da matriz e de P2
├── test_compras_entregas.py      # atribuição, ambiguidade, diferenças
├── test_compras_lista.py         # filtros, exercício, NF, vazio, concordância (R2), SC-006
├── test_compras_pedido_historico.py  # US2 pela página
├── test_compras_linha_do_tempo.py    # PR 2: puro e pela rota
└── test_compras_registros.py         # PR 2: mudanças, transições, classificação, alterações
```

**Structure Decision**: tudo no app `compras`, como a spec 014. Três módulos puros novos carregam as
regras; `consultas.py` monta as fotos; `importacao.py` e `servicos.py` continuam as portas de gravação.

## Entrega em PRs empilhados

### Regras da pilha

As mesmas da spec 014:
- **Base**: o PR 0 (`claude/project-thread-e9ymp2` → `develop`) leva o desenho, a spec, as decisões e
  este plano. Cada PR seguinte tem como base a branch do anterior.
- **Cada PR passa os portões sozinho** (`pytest`, `ruff check`, `ruff format --check`,
  `makemigrations --check`), deixa a produção funcionando se o deploy parar nele e atualiza o
  `CLAUDE.md`.
- **Merge de baixo para cima, um de cada vez, pelo usuário**, em `develop`; nunca pelo botão de stack.
  Depois que o PR k entra, troca-se a base do k+1 e rebaseia-se sobre `origin/develop`, com
  `--force-with-lease` só na própria branch `claude/*`.
- **Produção** só por tag e imagem aprovada, a pedido do usuário.

### Os PRs

| # | Branch | Base | Entrega | Requisitos | Migration |
|---|---|---|---|---|---|
| 0 | `claude/project-thread-e9ymp2` | `develop` | desenho, spec, decisões, plano, pesquisa, modelo, contratos, quickstart, tarefas | — | — |
| 1 | `claude/historico-1-lista-e-pedido` | 0 | US1 e US2 no modo filtrado | FR-001–014, 028 (parte) | `compras/0009`, `compras/0010` |
| 2 | `claude/historico-2-linha-do-tempo` | 1 | US3 e os registros desde a implantação | FR-015–019, 028 | `compras/0011` |
| 3 | `claude/historico-3-fora-e-marca` | 2 | US5 (D5, revisita) e a marca de importação completa | FR-021 (marca), 024–027 | `compras/0012` |
| 4 | `claude/historico-4-modo-completo` | 3 | US4 e o 07.13 sem filtro, **só depois do registro de P6** | FR-020–023; SC-003, SC-005 | a definir |

#### PR 1. Lista e pedido (modo filtrado)

- **O quê**:
  - `compras/situacao.py` com `situacao_filtrada` (P2) e `situacao_completa` (P1, já testada por
    tabela, mas sem uso até o PR 4, porque sem a marca de importação completa o modo é sempre filtrado);
  - `consultas.fotos_dos_pedidos` e `estados_dos_pedidos` passando a usá-la (o Com saldo não muda);
  - lista: filtros de R3, exercício (R5), busca por NF (R4), contagem do vazio e o link "Todos" (R6),
    colunas Situação (com a origem) e Última entrega;
  - pedido: a tabela de itens de FR-007, o estoque pelo de/para (R7), o quadro Entregas e as
    diferenças (R8), "Item ausente do relatório", a recusa de recebimento de outro exercício pela rota;
  - índices de NF.
- **Não muda**: a importação, o robô, a conciliação, os serviços de recebimento.
- **Pronto quando**: as US1 e US2 passam no modo filtrado; o teste de SC-006 passa; a medição de P7 das
  três operações da lista e da abertura do pedido (sem linha do tempo) foi feita numa cópia (quickstart).

#### PR 2. Linha do tempo

- **O quê**:
  - os quatro registros e `PedidoCompra.criado_por` (`compras/0011`), com admin só leitura;
  - a importação grava a posição inicial, as mudanças por campo, as transições e o `criado_por` (R9);
  - `compras/classificacao.py` chamado no fim da importação aceita, na transação dela (R10);
  - `servicos` grava `AlteracaoRecebimento` em editar, cancelar e no `cancelar` de
    `resolver_recebimento`, e reclassifica o pedido ausente em `resolver_recebimento`,
    `cancelar_recebimento` e `ligar_a_mao` (`classificacao.registrar_pedido`, R10);
  - `compras/historico.py` e a seção Linha do tempo do pedido, com o bloco de 100 e a rota
    `compras:pedido_historico` (R11), o início da cobertura no legado (FR-019).
- **Não muda**: o robô; a ordem das gravações de `servicos` (só acrescenta a linha de auditoria).
- **Pronto quando**: a US3 passa; a importação repetida não gera evento; a rejeitada não publica nada; a
  medição de P7 das duas operações da linha do tempo foi feita com 5.000 eventos sintéticos numa cópia; o
  aumento da duração da importação de pedidos pela classificação foi medido (quickstart, seção 4).

#### PR 3. Entrada de fora em pedido zerado e marca de importação (esboço)

- `EntradaForaDoCentral.sem_reserva` e o desvio de D5 em `_entrada_de_fora` (R14), com a posição oficial
  mais recente já aceita (FR-024) e a trava aberta intacta (FR-025);
- `revisitar_pendentes` no fim de cada importação aceita, fora da transação dela (FR-026, FR-027);
- `ImportacaoPedidos` (R13), gravada por toda importação: até o PR 4, `filtro=com_saldo` e
  `completa=False`.
- Detalhar quando o PR 2 entrar.

#### PR 4. Modo completo (esboço; só depois de P6)

- `baixar_pedidos_compra(com_saldo=False)` (R15), `ImportacaoPedidos.completa=True` na extração
  automática homologada, `TransicaoPedido.EXCLUIDO` pela prova de exclusão, o modo do exercício passando a
  `completo` e a classificação "Conclusão confirmada pelo SCPI" / "Classificação revista";
- a US4 inteira e SC-003/SC-005;
- se P6 falhar, o PR não é aberto e a spec fica no modo filtrado (tabela de modos).

## Complexity Tracking

Sem violações da constituição.
