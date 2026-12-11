# Feature Specification: Histórico dos pedidos de compra

**Feature Branch**: `claude/project-thread-e9ymp2` (a partir de `develop`)

**Created**: 2026-12-11

**Status**: Draft

**Input**: User description: na área Compras, os pedidos de compra somem depois de recebidos e de as
entradas serem lançadas pelas automações, e o histórico se perde. O usuário quer acompanhar o histórico
completo de um pedido de compra, mesmo depois de ele ter sido atendido por inteiro.

Decisões do usuário em 2026-12-11, numa conversa de design antes desta especificação (registro completo
em `docs/superpowers/specs/2026-12-11-historico-pedidos-compra-design.md`):
- **o histórico mostra** as datas dos recebimentos, os materiais, as quantidades do pedido e o estoque
  atual de cada material (D1);
- **importar os pedidos do SCPI também depois de zerados**, e mostrar uma **linha do tempo** do pedido
  (D2);
- **buscar o pedido pelo número da NF** (D3);
- **não carregar as entregas de antes do Central** começar a conferir: elas continuam só somadas no
  "Já entrou" (D4);
- **não travar o pedido já zerado no SCPI e sem recebimento aberto** por causa de uma entrada feita
  direto no SCPI: a entrada só é registrada (D5).

## Contexto

Fatos observados no código em 11/12/2026:

| # | Fato | Fonte |
|---|------|-------|
| F1 | Nada é apagado: o pedido, os itens, os recebimentos e as entradas de fora do Central ficam no banco, e a página do pedido abre pelo endereço. | `compras/models.py`, `compras/views.py` |
| F2 | A lista de pedidos só mostra pedidos do exercício corrente com item disponível (saldo > 0, presente, controle por quantidade, no cadastro) ou com recebimento aberto. | `compras.views.pedidos` |
| F3 | A importação usa o 07.13 com "Apenas com saldo a entregar". O pedido que zera para de vir e fica "Ausente da última importação": entregue, anulado e excluído ficam iguais. | spec 014 R3, `compras/importacao.py` |
| F4 | O "Já entrou" e o saldo do item ficam como estavam na última importação em que ainda havia saldo: o pedido concluído não mostra a última entrega. | `compras/importacao.py` |
| F5 | O pedido criado e entregue entre duas importações nunca chega ao Central, e a entrada de um pedido que o Central não conhece é ignorada e apagada em 60 dias. | `compras.conciliacao.conciliar_fora`, `compras/limpeza.py` |
| F6 | A entrada feita direto no SCPI num pedido conhecido vira uma entrada de fora do Central, reserva saldo e trava o pedido, mesmo que ele já esteja zerado. | `compras.conciliacao._entrada_de_fora` |
| F7 | A rotina diária extrai as entradas (9 dias para trás) antes de importar os pedidos. | `atualizar_catalogo` |
| F8 | O 07.13 sem o filtro de saldo **nunca foi rodado no SCPI real**: não se sabe o tempo, o tamanho nem se grava algo no pedido. | spec 014 R3 |

## Dependências

- **Spec 014 (entrada por pedido)**: pedidos, recebimentos, entradas de fora do Central, travas e a
  explicação do "Já entrou". Esta spec muda uma regra dela (D5) e a fonte da importação (D2).
- **Spec 012 (papéis de acesso)**: as telas continuam com a permissão de receber compras.
- **Conferência no SCPI real** (F8): bloqueia a parte da importação (User Story 4), não as demais.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Achar e abrir um pedido já concluído (Priority: P1)

Quem cuida das compras procura um pedido que já foi entregue por inteiro, pelo número, pelo
fornecedor, por um código de material ou pela NF, e o encontra na lista com a situação certa.

**Why this priority**: é a queixa do usuário: o pedido some. Sem achá-lo, nada mais adianta.

**Independent Test**: com um pedido que não está mais na última importação e cujos recebimentos
foram lançados, filtrar por "Concluídos" e buscar pelo número da NF de um dos recebimentos; o pedido
aparece e abre.

**Acceptance Scenarios**:

1. **Given** um pedido que saiu da última importação, **When** o usuário escolhe o filtro "Todos",
   **Then** o pedido aparece na lista com a sua situação.
2. **Given** o filtro padrão, **When** o usuário abre a lista, **Then** ela mostra os mesmos pedidos
   de hoje (com saldo ou com recebimento aberto).
3. **Given** um recebimento com a NF 1234 (guardada sem zeros à esquerda), **When** o usuário busca
   "001234" ou "1234", **Then** o pedido desse recebimento aparece.
4. **Given** uma entrada de fora do Central com a NF 5678, **When** o usuário busca "5678", **Then** o
   pedido dela aparece.
5. **Given** o filtro padrão e uma busca que só acha pedidos concluídos, **When** a lista volta vazia,
   **Then** ela avisa quantos pedidos de outra situação casam a busca e leva ao filtro "Todos".
6. **Given** pedidos de um exercício anterior, **When** o usuário escolhe esse exercício, **Then** eles
   aparecem, sem aceitar recebimento.

---

### User Story 2 - Ver o que foi pedido, o que entrou e o estoque de hoje (Priority: P1)

No pedido, o usuário vê por item o que foi pedido, o anulado, o que já entrou segundo o SCPI, o que o
Central recebeu, a data da última entrada e o estoque atual do material; e, num quadro de entregas,
cada NF com data, materiais e quantidades.

**Why this priority**: são os dados que o usuário pediu (D1).

**Independent Test**: um pedido com dois recebimentos lançados e uma entrada de fora do Central mostra
três entregas em ordem de data e, por item, o recebido e o estoque atual.

**Acceptance Scenarios**:

1. **Given** um item com dois recebimentos lançados, **When** o usuário abre o pedido, **Then** a
   coluna "Recebido pelo Central" é a soma dos dois e a "Última entrada" é a data do mais recente.
2. **Given** uma entrada de fora do Central, **When** o usuário abre o pedido, **Then** o quadro
   Entregas a mostra com a data de entrada e a NF da requisição do SCPI, marcada como "fora do
   Central".
3. **Given** um item cujo "Já entrou" do SCPI é maior que tudo o que tem registro, **When** o usuário
   abre o pedido, **Then** a diferença aparece como "entrou por fora, sem registro".
4. **Given** um material com par de/para, **When** o usuário abre o pedido, **Then** o estoque mostrado
   é o do código canônico, com a indicação de que vem dele, e a data do estoque.
5. **Given** um recebimento cancelado, **When** o usuário abre o pedido, **Then** ele não soma no
   recebido e não aparece como entrega.

---

### User Story 3 - Linha do tempo do pedido (Priority: P2)

No pedido, o usuário vê em ordem de data tudo o que aconteceu: quando o Central viu o pedido, as
mudanças vindas do SCPI, cada recebimento preparado, alterado, cancelado ou lançado, as verificações e
os vereditos da conferência, as entradas de fora, as travas e os destraves, e quando o pedido foi
concluído, anulado ou excluído.

**Why this priority**: responde "o que aconteceu e quando" num lugar só (D2), mas os dados da
User Story 2 já respondem as perguntas principais.

**Independent Test**: um pedido com recebimento lançado, uma trava destravada e duas importações que
mudaram o "Já entrou" mostra esses eventos em ordem, o mais recente em cima.

**Acceptance Scenarios**:

1. **Given** uma importação que muda o "Já entrou" de um item, **When** o usuário abre o pedido,
   **Then** a linha do tempo mostra a data da importação, o item e o valor de antes e de depois.
2. **Given** uma importação que não muda nada no item, **When** o usuário abre o pedido, **Then** ela
   não aparece na linha do tempo.
3. **Given** um pedido importado antes desta spec, **When** o usuário abre o pedido, **Then** a linha do
   tempo mostra os eventos que já tinham data (recebimentos, travas, conferências, entradas de fora) e
   avisa que as mudanças do SCPI só são registradas a partir da implantação.
4. **Given** um pedido com mais de 100 eventos, **When** o usuário abre o pedido, **Then** os mais
   antigos ficam recolhidos e se abrem num clique.

---

### User Story 4 - Pedido concluído com os números finais do SCPI (Priority: P2)

A importação passa a trazer também os pedidos e itens zerados. Com isso o "Já entrou" e o anulado
finais vêm do SCPI, e a situação do pedido distingue Concluído, Anulado e Excluído do SCPI.

**Why this priority**: sem ela, o pedido concluído aparece com a última entrega faltando (F4) e o
pedido entregue entre duas importações não existe (F5). Depende da conferência no SCPI real (F8).

**Independent Test**: com um CSV do 07.13 sem o filtro, um pedido com todos os itens zerados e algo
entregue fica Concluído; um com tudo anulado fica Anulado; um que some fica Excluído do SCPI.

**Acceptance Scenarios**:

1. **Given** um pedido presente com todos os itens com saldo 0 e algo entregue, **When** a importação
   termina, **Then** a situação é Concluído e o "Já entrou" é o do relatório.
2. **Given** um pedido presente com todos os itens com saldo 0 e nada entregue, **When** a importação
   termina, **Then** a situação é Anulado.
3. **Given** um pedido que estava presente e não vem no relatório, **When** a importação termina,
   **Then** ele fica Excluído do SCPI, nada é apagado e a proteção contra relatório cortado conta como
   hoje.
4. **Given** pedidos que estavam ausentes antes desta spec e voltam no relatório sem filtro, **When**
   a primeira importação termina, **Then** eles deixam de ser ausentes, e isso não conta como "itens que
   sumiram".
5. **Given** um aumento do "Já entrou" que zera o saldo, **When** a importação termina, **Then** ele é
   explicado (ou trava) pelas mesmas regras de qualquer aumento.
6. **Given** um pedido com saldo, **When** o usuário o abre, **Then** os saldos, as reservas e a oferta
   de recebimento são os de hoje.

---

### User Story 5 - Entrada de fora num pedido zerado (Priority: P3)

Uma entrada feita direto no SCPI num pedido que já está zerado no SCPI e sem recebimento aberto só é
registrada no histórico, sem travar o pedido (D5).

**Why this priority**: evita travas sem nada a proteger, que só viriam a aparecer com a User Story 4.

**Independent Test**: um pedido com saldo 0 em todos os itens, sem recebimento aberto, recebe uma
entrada de fora do Central: ela aparece em Entregas e o pedido não fica travado.

**Acceptance Scenarios**:

1. **Given** um pedido zerado e sem recebimento aberto, **When** a conciliação acha uma entrada de fora,
   **Then** ela é registrada e nenhuma trava é criada.
2. **Given** um pedido com saldo em algum item **ou** com recebimento aberto, **When** a conciliação acha
   uma entrada de fora, **Then** o comportamento é o de hoje (reserva e trava).

### Edge Cases

- **Pedido recriado na virada do exercício** (spec 014 F13): o mesmo número em dois exercícios são dois
  pedidos; a busca acha os dois, e cada um mostra o seu exercício.
- **NF repetida em fornecedores diferentes**: a busca mostra todos os pedidos que a têm.
- **Entrada de fora com data errada** (fora do período da extração): continua sem registro; a diferença
  aparece como "entrou por fora, sem registro".
- **Entrada sem número de pedido**: não se liga a pedido nenhum e não aparece no histórico.
- **Pedido entregue e anulado em parte**: é Concluído; o anulado aparece no item.
- **Item com controle por valor** (`T`): aparece com os números do SCPI; não conta no "% entregue" nem
  no recebido pelo Central.
- **Material fora do cadastro ou oculto**: o item aparece sem nome e sem estoque, com o código.
- **Excluído do SCPI com recebimento aberto**: o recebimento continua bloqueado como hoje (spec 014).
- **Pedido de outro exercício**: aparece com essa situação; a importação nunca o toca.

## Requirements *(mandatory)*

### Functional Requirements

**Lista de pedidos**

- **FR-001**: A lista MUST oferecer os filtros Com saldo (padrão, igual à lista de hoje), Com
  recebimento aberto, Travados, Concluídos, Anulados ou excluídos e Todos.
- **FR-002**: A lista MUST oferecer o filtro de exercício, com o atual por padrão e os anteriores que
  existirem.
- **FR-003**: A busca MUST casar também o número da NF dos recebimentos (ignorando zeros à esquerda) e
  das entradas de fora do Central, além do que já casa hoje.
- **FR-004**: Com um filtro diferente de Todos e nenhum resultado, a lista MUST dizer quantos pedidos de
  outras situações casam a busca e oferecer o filtro Todos.

**Pedido**

- **FR-005**: O pedido MUST mostrar por item: material, pedido, anulado, já entrou (SCPI), recebido pelo
  Central, última entrada, saldo do SCPI, reservado, saldo livre, estoque atual com a data e situação.
- **FR-006**: "Recebido pelo Central" MUST somar só os itens dos recebimentos lançados.
- **FR-007**: O estoque atual MUST ser o do código canônico quando o material tem par de/para, indicando
  isso.
- **FR-008**: O pedido MUST ter o quadro Entregas: uma linha por recebimento lançado e por entrada de
  fora do Central, em ordem de data de entrada, com NF, requisição do SCPI, materiais e quantidades e a
  origem (Central, com o rótulo do recebimento, ou fora do Central).
- **FR-009**: Quando o "Já entrou" de um item for maior que a soma das entregas registradas, o pedido
  MUST mostrar a diferença como "entrou por fora, sem registro".
- **FR-010**: O pedido MUST continuar abrindo em qualquer situação e só oferecer recebimento nas
  situações em que a spec 014 já oferece.

**Linha do tempo**

- **FR-011**: O pedido MUST mostrar a linha do tempo com os eventos: visto pela primeira vez; mudança do
  SCPI por item (campo, antes, depois); recebimento preparado, alterado, cancelado, lançado (robô ou à
  mão), em verificação, com erro, liberado; veredito da conferência (o primeiro conclusivo e cada
  mudança de veredito); entrada de fora do Central; travado e destravado (com o motivo); concluído,
  anulado, excluído do SCPI e de volta ao relatório.
- **FR-012**: A importação MUST registrar, na mesma transação da gravação, cada mudança de quantidade,
  anulado, já entrou e saldo de cada item, e a importação em que cada pedido apareceu pela primeira vez.
  Os registros nunca são apagados.
- **FR-013**: Os eventos MUST vir em ordem de data, o mais recente em cima; acima de 100, os mais
  antigos ficam recolhidos.
- **FR-014**: Para pedidos anteriores à implantação, a linha do tempo MUST avisar que as mudanças do
  SCPI só aparecem a partir dela.

**Importação**

- **FR-015**: A importação MUST trazer o 07.13 sem "Apenas com saldo a entregar", mantendo a leitura
  tudo ou nada e a conferência das quantidades também nos itens zerados.
- **FR-016**: A situação do pedido MUST ser calculada (nunca guardada): Com saldo (e as situações de
  hoje: disponível, travado, precisa de conferência), Concluído, Anulado, Excluído do SCPI, De outro
  exercício.
- **FR-017**: A proteção contra relatório cortado MUST continuar contando os sumidos sobre os presentes
  na importação anterior; pedidos que voltam não contam como sumidos.
- **FR-018**: A importação MUST continuar sem gravar nada no pedido do SCPI; a fonte nunca é o 01.08.03.

**Entradas de fora do Central**

- **FR-019**: A entrada de fora do Central num pedido com saldo 0 em todos os itens e sem recebimento
  aberto MUST ser registrada sem trava (D5); nos demais casos, o comportamento da spec 014 não muda.
- **FR-020**: Entregas e linha do tempo MUST usar a data de entrada e a NF da requisição do SCPI ligada
  à entrada de fora, não o momento em que o Central a viu.

**Acesso**

- **FR-021**: As telas MUST continuar com a permissão de receber compras; rota nova, se houver, entra na
  tabela de rotas no mesmo PR.

### Key Entities *(include if feature involves data)*

- **Pedido de compra** (existe): ganha a importação em que apareceu pela primeira vez. A situação passa
  a ter Concluído, Anulado e Excluído do SCPI.
- **Mudança de item do pedido** (nova): item, importação, campo, valor de antes e de depois. Só
  mudanças, para sempre.
- **Recebimento, entrada de fora do Central, trava, tentativa e conferência** (existem): fonte dos
  eventos da linha do tempo e das entregas; não mudam.
- **Material** (existe): fonte do estoque atual e da data do estoque.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% dos pedidos do exercício, em qualquer situação, são achados pela lista com o filtro
  Todos.
- **SC-002**: Um pedido concluído é achado pela NF de qualquer um dos seus recebimentos lançados em uma
  busca.
- **SC-003**: Depois da primeira importação sem o filtro, o "Já entrou" de 100% dos itens de pedidos
  concluídos bate com o do SCPI.
- **SC-004**: O usuário responde "quando chegou cada NF deste pedido e quanto há em estoque hoje" sem
  sair da página do pedido.
- **SC-005**: A rotina diária continua terminando dentro da janela estável do SCPI (7h–17h), com a
  importação sem filtro.
- **SC-006**: Nenhum pedido com saldo muda de situação, de saldo livre ou de oferta de recebimento por
  causa desta spec.

## Assumptions

- O 07.13 sem o filtro traz as mesmas colunas, não grava no pedido e sai em tempo razoável. Se a
  conferência no SCPI real (F8) desmentir, a User Story 4 sai do escopo e a situação de concluído é
  deduzida pelos recebimentos (o pedido ausente cujo recebido cobre o pedido).
- As entregas de antes do Central ficam só somadas no "Já entrou" (D4).
- Exportar para planilha, prazo de entrega e relatórios gerenciais ficam fora.
- As colunas "% entregue" e "Última entrega" na lista são proposta, a confirmar no plano.
- Entrega em PRs empilhados: telas com o que já existe (User Stories 1 e 2, com a situação deduzida),
  linha do tempo (User Story 3), importação sem filtro e entrada de fora sem trava (User Stories 4 e 5).
