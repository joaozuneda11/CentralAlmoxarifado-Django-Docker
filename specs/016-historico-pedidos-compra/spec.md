# Feature Specification: Histórico dos pedidos de compra

**Feature Branch**: `claude/project-thread-e9ymp2` (a partir de `develop`)

**Created**: 2026-12-11 · **Revisada**: 2026-12-11, com o parecer de revisão e as decisões P1 a P7

**Status**: Decisões de produto fechadas. US1, US2 e US3 podem ser planejadas no modo filtrado. O modo
completo e a US4 dependem da aprovação do 07.13 pelo protocolo de P6. Os critérios de P6 e P7 estão
definidos, mas falta medir.

**Input**: User description: na área Compras, os pedidos de compra somem depois de recebidos e de as
entradas serem lançadas pelas automações, e o histórico se perde. O usuário quer acompanhar o histórico
completo de um pedido de compra, mesmo depois de ele ter sido atendido por inteiro.

## Decisões do usuário

Tomadas em 2026-12-11 numa conversa de design antes desta especificação. O registro completo está em
`docs/superpowers/specs/2026-12-11-historico-pedidos-compra-design.md`. Esta revisão não muda nenhuma
delas.

- **D1**: o histórico mostra as datas dos recebimentos, os materiais, as quantidades do pedido e o
  estoque atual de cada material.
- **D2**: importar os pedidos do SCPI também depois de zerados, e mostrar uma linha do tempo do pedido.
- **D3**: buscar o pedido pelo número da NF.
- **D4**: não carregar as entregas de antes do Central começar a conferir. Elas continuam só somadas no
  "Já entrou".
- **D5**: não travar o pedido já zerado no SCPI e sem recebimento aberto por causa de uma entrada feita
  direto no SCPI. A entrada só é registrada.

## Parecer de revisão (2026-12-11)

**Aprovação parcial.** O parecer considerou bem definidos três pontos:
- a consulta de pedidos já conhecidos pelo Central;
- a soma dos recebimentos lançados;
- a exibição das entregas identificadas.

Os bloqueios B1 a B6 estão incorporados abaixo, cada um onde se aplica:

| ID | Achado | Onde está nesta spec |
|---|---|---|
| B1 | Saldo zero não identifica a causa: o subpedido também zera o saldo | Matriz de situações, P1 |
| B2 | Sem o 07.13 completo, as outras histórias mudam | Modos de operação |
| B3 | Falta uma regra testável para a conclusão deduzida | Matriz de situações, P2 |
| B4 | A conciliação roda antes da importação que provaria o saldo zero | US5, P3 |
| B5 | As fontes atuais não reconstroem todos os eventos prometidos | Fontes dos eventos, FR-012 |
| B6 | A entrada externa não identifica o item quando o código se repete no pedido | US2, P4 |

O texto que o parecer sugeriu entrou como requisito onde não continha decisão de produto. As decisões
que ele pedia (P1 a P7) foram tomadas pelo usuário na mesma data e estão na seção seguinte.

## Contexto

Fatos observados no código em 11/12/2026:

| # | Fato | Fonte |
|---|------|-------|
| F1 | Nada é apagado. O pedido, os itens, os recebimentos e as entradas de fora do Central ficam no banco, e a página do pedido abre pelo endereço. | `compras/models.py`, `compras/views.py` |
| F2 | A lista só mostra pedidos do exercício corrente com item disponível ou com recebimento aberto. Item disponível: saldo > 0, presente, controle por quantidade e no cadastro. | `compras.views.pedidos` |
| F3 | A importação usa o 07.13 com "Apenas com saldo a entregar". O pedido que zera deixa de vir e fica "Ausente da última importação": entregue, anulado e excluído ficam iguais. | spec 014 R3, `compras/importacao.py` |
| F4 | O "Já entrou" e o saldo ficam como estavam na última importação em que ainda havia saldo. O pedido concluído não mostra a última entrega. | `compras/importacao.py` |
| F5 | O pedido criado e entregue entre duas importações nunca chega ao Central. A entrada de um pedido que o Central não conhece é ignorada e apagada em 60 dias. | `compras.conciliacao.conciliar_fora`, `compras/limpeza.py` |
| F6 | A entrada feita direto no SCPI num pedido conhecido vira uma entrada de fora do Central: reserva saldo e trava o pedido, mesmo que ele já esteja zerado. | `compras.conciliacao._entrada_de_fora` |
| F7 | A rotina diária (07h15) extrai as entradas, olhando 9 dias para trás, **antes** de importar os pedidos. | `deploy/crontab`, `atualizar_catalogo` |
| F8 | O 07.13 sem o filtro de saldo **nunca foi rodado no SCPI real**: não se sabe o tempo, o tamanho, a cobertura nem se ele grava algo no pedido. | spec 014 R3 |
| F9 | No item controlado por quantidade, o saldo é `QTD − QTDANU − QTDENT − QTDPEDIDA`. O que passou a subpedido também zera o saldo, sem ter entrado nem sido anulado. | contrato do 07.13 (spec 014) |
| F10 | O recebimento guarda só o instante e o autor da **última** alteração. Duas edições seguidas não se reconstroem. | `Recebimento.alterado_em` |
| F11 | A entrada de fora guarda código e quantidade, não o item do pedido. | `EntradaForaDoCentral.itens` |
| F12 | A importação aborta quando marcaria como sumidos mais de 20% dos itens antes presentes, com pelo menos 10, salvo `--forcar`. | `compras/importacao.py` |
| F13 | O CSV manual aceita `--exercicio` e pode ter sido gerado com o filtro antigo. | `importar_pedidos_compra` |
| F14 | A espera pela geração do 07.13 é de 5 minutos. A rotina começa às 07h15, então há 9h45 até as 17h. | `scpi/relatorios.py`, `deploy/crontab` |

## Dependências

- **Spec 014 (entrada por pedido)**: pedidos, recebimentos, entradas de fora, travas e a explicação do
  "Já entrou". Esta spec muda uma regra dela (D5) e a fonte da importação (D2).
- **Spec 012 (papéis de acesso)**: as telas continuam com a permissão de receber compras.
- **Aprovação do 07.13 sem filtro no SCPI real** (F8), pelo protocolo de P6. Ela decide em qual modo de
  operação a spec é entregue.

## Decisões P1 a P7 (2026-12-11)

O usuário decidiu as pendências da revisão anterior. O texto integral está em
[`decisoes.md`](decisoes.md) e vale onde esta spec parecer divergir dele. Resumo:

- **P1, situação e prova de exclusão.** A matriz do modo completo está abaixo. Só a extração automática
  homologada prova uma exclusão; o CSV enviado à mão nunca prova, nem com `--forcar`.
- **P2, conclusão deduzida.** Vale desde o primeiro PR e entra no filtro "Concluídos", sempre com
  "deduzida pelos recebimentos". A regra corrigida compara, por item, a soma dos recebimentos lançados
  com `QTD − QTDANU`. A posição oficial completa prevalece sobre a dedução.
- **P3, entrada externa em pedido zerado.** D5 usa a posição oficial mais recente já aceita no instante
  do vínculo. A trava já aberta continua. A requisição de pedido desconhecido fica pendente e é
  revisitada depois de cada importação aceita.
- **P4, apresentação.**
  - A busca por NF cobre todos os estados.
  - A entrada externa com código repetido aparece como "Item do pedido não identificado".
  - O estoque segue a regra do de/para.
  - "Última entrega" entra na lista; "% entregue" fica fora.
  - O SC-002 aceita um clique em "Todos".
- **P5.** Há a opção "Todos os exercícios".
- **P6.** Protocolo de aprovação do 07.13: dois responsáveis, três ciclos, 30 pedidos e uma janela com
  margem.
- **P7.** p95 ≤ 2,0 s por operação, com o cenário de medição definido.

## Modos de operação (B2)

A spec funciona em dois modos. O **modo filtrado** vale do primeiro PR até a aprovação do 07.13 (P6). Se
a aprovação não vier, ele vale para sempre.

| | Modo completo (07.13 aprovado por P6) | Modo filtrado (fonte atual) |
|---|---|---|
| Pedido entregue entre duas importações (F5) | Aparece | Continua invisível |
| Pedido que some do relatório | **Excluído do SCPI**, se a prova de P1 vale | **Conclusão deduzida** (P2) ou **Situação final não confirmada** |
| Números finais do item | Os do SCPI | Os da última posição com saldo, com a data dessa posição |
| Situações da matriz | Todas as do modo completo | Com saldo, Conclusão deduzida, Situação final não confirmada e as indicações |
| Eventos de encerramento e retorno (US3) | Da importação, com a causa | "Saiu da importação" e "voltou à importação", sem causa |
| D5 (US5) | Vale com zero comprovado na posição aceita (P3) | Vale só se a última posição aceita do pedido for zerada em todos os itens, o que quase não acontece |
| Revisita das requisições pendentes (P3) | Vale | Vale |
| SC-001 | Todos os pedidos do exercício no SCPI | Só os pedidos que o Central conhece |
| SC-003 e a parte do relatório completo em SC-005 | Valem | Não se aplicam |

A US1, a US2 e a US3 são entregues e homologadas no modo filtrado. A US4 só existe no modo completo.

## Matriz de situações (B1, B3, P1, P2)

A situação é calculada e nunca guardada. Lista, página e linha do tempo usam a mesma regra. Sempre que a
situação aparece, ela traz a origem da classificação: "posição do SCPI de dd/mm" ou "deduzida pelos
recebimentos".

### Modo completo (P1)

`Q` é o item controlado por quantidade; `T`, o controlado por valor. As regras se aplicam **na ordem**;
vale a primeira que casar.

| # | Condição | Situação exibida |
|---|---|---|
| 1 | Pedido presente numa importação completa aceita deixa de constar na próxima importação completa aceita do mesmo exercício | **Excluído do SCPI**, com a data da detecção |
| 2 | Pedido presente com algum item `Q` presente e saldo positivo | **Com saldo**, com a disponibilidade, as travas e a "precisa de conferência" da spec 014 |
| 3 | Pedido presente, sem saldo positivo conhecido em `Q`, com item antes conhecido que desapareceu | **Situação final não confirmada**. A linha ausente mostra **Item ausente do relatório**, a última posição e a data dela |
| 4 | Pedido presente só com itens `T` | **Controle por valor**, com os valores do SCPI |
| 5 | Todos os `Q` presentes e zerados, com subpedido (`QTDPEDIDA > 0`) em pelo menos um | **Saldo encerrado com subpedido**. Vale para subpedido integral ou parcial, mesmo que outra parte tenha sido entregue ou anulada |
| 6 | Todos os `Q` presentes e zerados, sem subpedido, com alguma quantidade entregue | **Concluído**. Inclui a entrega parcial com o restante anulado |
| 7 | Todos os `Q` presentes e zerados, sem entrega nem subpedido, com toda a quantidade pedida comprovadamente anulada e algum anulado positivo | **Anulado** |
| 8 | Nenhuma prova de encerramento | **Situação final não confirmada** |

Regras que valem junto com a matriz:
- **Pedido misto `Q` + `T`**: a matriz vale para os itens `Q`, e o rótulo ganha "quanto aos itens por
  quantidade". Os itens `T` continuam visíveis, um a um.
- **De outro exercício**: é uma indicação a mais. A situação histórica fica, e o pedido não aceita
  recebimento novo.
- **Travado** e **Com recebimento aberto**: são condições pesquisáveis, mesmo junto de outra situação.

**Prova de exclusão.** Só a extração automática homologada, com exercício e filtro conhecidos e com a
importação aceita, forma a sequência de posições completas. O CSV enviado à mão atualiza os itens que
traz, como na spec 014. A ausência de linhas nele não prova exclusão, nem com `--forcar`. Pedido ausente
antes da primeira posição completa continua com "Situação final não confirmada" até surgir evidência
nova.

### Modo filtrado (P2)

| Situação | Prova |
|---|---|
| Com saldo | Como hoje |
| **Conclusão deduzida** ("deduzida pelos recebimentos", entra em "Concluídos") | A regra abaixo, inteira |
| **Situação final não confirmada** | Ausente sem conclusão deduzida |

A conclusão deduzida exige tudo isto:
- o pedido está ausente da última importação filtrada;
- ele tem pelo menos um item `Q` e só itens `Q` conhecidos;
- ele não tem recebimento aberto nem quantidade passada a subpedido;
- para **cada item conhecido**, a soma dos recebimentos lançados ligados àquela linha e unidade é
  **igual a `QTD − QTDANU`** da última posição conhecida do item;
- há pelo menos uma entrega positiva no pedido.

Excesso, unidade incompatível ou dados insuficientes dão "Situação final não confirmada". O "Já
entrou", as entradas externas e as entregas de antes do Central não entram na soma.

**Mudança de classificação.** Quando surge uma posição oficial completa, ela prevalece:
- se confirma a dedução, grava o evento "Conclusão confirmada pelo SCPI";
- se diverge, grava "Classificação revista", com a situação anterior, a nova, a data e a importação.

Se o pedido volta com saldo ainda no modo filtrado, o retorno é gravado e a conclusão deduzida sai na
hora. O histórico guarda a classificação anterior.

## Fontes dos eventos da linha do tempo (B5)

| Evento | Origem | Instante | Identidade | Antes da implantação |
|---|---|---|---|---|
| Visto pela primeira vez | Importação que criou o pedido (registro novo) | Início da importação | Pedido | Não: o legado mostra "visto desde antes de dd/mm" (data da implantação) |
| Posição inicial e mudança do SCPI por item | Registro novo, gravado pela importação | Início da importação | Item, campo | Não |
| Saiu, voltou, item ausente, excluído | Registro novo de transição | Início da importação | Pedido ou item | Não; o legado só mostra o `ausente_desde` atual |
| Mudança de situação (concluído, anulado, saldo encerrado com subpedido, conclusão deduzida, conclusão confirmada pelo SCPI, classificação revista) | Registro novo de classificação, gravado quando a situação calculada muda após uma importação ou um recebimento | Momento da mudança | Pedido, situação anterior e nova | Não |
| Recebimento preparado | `Recebimento.preparado_em` | Gravado | Recebimento | Sim |
| Recebimento alterado | Registro novo por alteração (F10) | Gravado | Recebimento, versão | Só a última alteração, marcada como tal |
| Recebimento cancelado | Registro novo; no legado, o estado e o motivo | Gravado; no legado, sem instante próprio | Recebimento | Parcial |
| Lançado (robô ou à mão), em verificação, erro, liberado | `TentativaEntrada`, `lancado_em`, `via` | Gravado | Tentativa | Sim |
| Veredito da conferência (o primeiro conclusivo e cada mudança) | `ConferenciaRecebimento` | `criada_em` | Conferência | Sim |
| Entrada de fora do Central (com ou sem trava) | Requisição ligada | `DATAE` (só a data) | Requisição | Sim, se ligada |
| Travado e destravado | `TravaPedido` | `criada_em`, `destravada_em` | Trava | Sim |

A partir da implantação, cada transição prometida é preservada no momento em que acontece, inclusive o
fechamento e a reabertura. O estado atual continua calculado.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Achar e abrir um pedido já concluído (Priority: P1)

Quem cuida das compras procura um pedido que já foi entregue por inteiro e o encontra na lista com a
situação certa e a origem dela. A busca aceita o número, o fornecedor, o código de material ou a NF.

**Why this priority**: é a queixa do usuário: o pedido some.

**Independent Test**: no modo filtrado, um pedido que saiu da última importação, com recebimentos
lançados cobrindo cada item, aparece em "Concluídos" com "deduzida pelos recebimentos" e é achado pela
NF de um dos seus recebimentos.

**Acceptance Scenarios**:

1. **Given** um pedido que saiu da última importação, **When** o usuário escolhe "Todos", **Then** ele
   aparece com a situação da matriz e a origem da classificação.
2. **Given** o filtro padrão, **When** o usuário abre a lista, **Then** ela mostra, no exercício
   selecionado, os pedidos presentes com item elegível segundo F2 e os pedidos com recebimento aberto,
   como hoje.
3. **Given** um recebimento com a NF 1234, em qualquer estado (inclusive preparado ou cancelado),
   **When** o usuário busca "001234" ou "1234", **Then** o pedido aparece. **When** busca "12345",
   **Then** esse pedido não aparece.
4. **Given** uma entrada de fora com a NF 5678, **When** o usuário busca "5678", **Then** o pedido
   aparece. **Given** uma entrada de fora sem NF, **Then** ela não casa por NF.
5. **Given** dois fornecedores com a mesma NF, **When** o usuário a busca, **Then** os dois pedidos
   aparecem, cada um uma vez só.
6. **Given** uma busca cujo resultado no filtro atual está vazio, ou que acha outro pedido com a mesma
   NF, **When** outras situações casam a busca, **Then** a lista diz quantas (quando vazia) e oferece
   "Todos". Um clique troca o filtro, preservando o termo e o exercício.
7. **Given** um pedido de exercício anterior, **When** o usuário escolhe esse exercício, **Then** o
   pedido aparece e abre, e o servidor recusa um recebimento novo.
8. **Given** o mesmo número de pedido em dois exercícios, **When** o usuário escolhe "Todos os
   exercícios", **Then** as duas linhas aparecem, cada uma com o seu exercício, e cada uma abre o
   próprio histórico.
9. **Given** um pedido travado e zerado, ou um excluído com recebimento aberto, **When** o usuário usa
   "Travados" ou "Com recebimento aberto", **Then** o pedido aparece neles, mesmo com outra situação.
10. **Given** um pedido com recebimentos lançados e uma entrada externa, **When** o usuário vê a lista,
    **Then** a coluna "Última entrega" mostra a maior data entre eles. Sem entrega identificada, mostra
    "Sem entrega identificada".
11. **Given** um pedido que reaparece com saldo depois de ter tido a conclusão deduzida, **When** a
    importação termina, **Then** ele sai de "Concluídos" e volta a "Com saldo".

---

### User Story 2 - Ver o que foi pedido, o que entrou e o estoque de hoje (Priority: P1)

No pedido, cada item mostra o que foi pedido, o que foi anulado, o que passou a subpedido, o que já
entrou segundo o SCPI, o que o Central recebeu, a última entrada e o estoque atual. Um quadro de
entregas lista cada entrega identificada.

**Why this priority**: são os dados que o usuário pediu (D1).

**Independent Test**: um pedido com dois recebimentos lançados, um cancelado e uma entrada de fora
mostra três entregas e, por item, o recebido e o estoque atual.

**Acceptance Scenarios**:

1. **Given** um item com dois recebimentos lançados, **When** o usuário abre o pedido, **Then** o
   "Recebido pelo Central" é a soma dos dois.
2. **Given** um recebimento cancelado, **When** o usuário abre o pedido, **Then** ele soma zero em
   Entregas, no recebido e na última entrada, e continua na linha do tempo.
3. **Given** uma entrada de fora, **When** o usuário abre o pedido, **Then** Entregas a mostra com a
   `DATAE` e a NF da requisição ligada ("Sem NF" se vazia), marcada como "fora do Central".
4. **Given** uma entrada de fora cujo código está em **um só** item do pedido, **When** o usuário abre o
   pedido, **Then** ela conta na última entrada desse item.
5. **Given** uma entrada de fora cujo código está em **dois** itens, **When** o usuário abre o pedido,
   **Then** Entregas mostra uma linha com o código, a unidade, a quantidade, "Item do pedido não
   identificado" e os números dos itens candidatos. A última entrada desses itens não muda.
6. **Given** um item cujo "Já entrou" é maior que as entregas identificadas, sem ambiguidade de código,
   **When** o usuário abre o pedido, **Then** a diferença aparece como "Quantidade no SCPI sem entrega
   identificada no Central", sem NF, sem data e sem entrega fictícia.
7. **Given** uma entrada ambígua entre itens do mesmo código, **When** o usuário abre o pedido, **Then**
   a diferença para o SCPI aparece só no total daquele código e unidade, se forem comparáveis, e não por
   item.
8. **Given** entregas identificadas acima do último "Já entrou", **When** o usuário abre o pedido,
   **Then** a página mostra a data da posição do SCPI e sinaliza a divergência.
9. **Given** um material com par de/para cujo canônico está cadastrado, visível e com posição de estoque,
   **When** o usuário abre o pedido, **Then** o estoque é o do canônico, com esse código e a data, mesmo
   que o original esteja oculto. A linha comprada mantém o código original, e o original oculto fica sem
   nome.
10. **Given** o canônico (ou o original, sem par) oculto, ausente ou sem posição, **When** o usuário abre
    o pedido, **Then** aparece "Estoque indisponível". Com posição conhecida e saldo zero, aparece **0**,
    com a data.
11. **Given** uma entrada de fora posterior ao último lançamento do Central, **When** o usuário abre o
    pedido, **Then** a última entrada do item é a dela, quando ela é atribuível.

---

### User Story 3 - Linha do tempo do pedido (Priority: P2)

No pedido, o usuário vê em ordem os eventos da tabela "Fontes dos eventos", o mais recente em cima, com
o início da cobertura identificado.

**Why this priority**: responde "o que aconteceu e quando" (D2), e a US2 já responde as perguntas
principais.

**Independent Test**: um pedido com recebimento lançado, uma trava destravada e duas importações que
mudaram o "Já entrou" mostra esses eventos em ordem.

**Acceptance Scenarios**:

1. **Given** a primeira importação que vê um item depois da implantação, **When** ela é aceita,
   **Then** a posição inicial é registrada. A partir dela, cada campo que muda vira um evento com o
   valor de antes e o de depois.
2. **Given** o mesmo arquivo importado de novo sem mudança, **When** a importação termina, **Then**
   nenhum evento é acrescentado.
3. **Given** uma importação rejeitada, **When** ela termina, **Then** nenhuma mudança é publicada.
4. **Given** duas alterações seguidas de um recebimento depois da implantação, **When** o usuário abre o
   pedido, **Then** as duas aparecem.
5. **Given** um pedido que ganha a conclusão deduzida, e depois a confirmação pelo SCPI ou a revisão,
   **When** o usuário abre o pedido, **Then** a linha do tempo mostra cada classificação, com a
   anterior e a nova.
6. **Given** um pedido legado, **When** o usuário abre o pedido, **Then** só aparecem fatos datados, e a
   linha do tempo diz desde quando a cobertura vale.
7. **Given** eventos no mesmo dia em que uma das fontes só tem a data (`DATAE`), **When** a lista é
   montada, **Then** a ordem segue uma regra fixa e estável, a definir no plano.
8. **Given** 100 eventos, **Then** todos aparecem. **Given** 101, **Then** aparecem os 100 mais
   recentes, e o restante se abre em blocos de até 100, em ordem estável, sem perda nem repetição.

---

### User Story 4 - Pedido com os números finais do SCPI (Priority: P2, só no modo completo)

A importação passa a trazer os pedidos e itens zerados. O "Já entrou", o anulado e o subpedido finais
vêm do SCPI, e a situação segue a matriz do modo completo (P1).

**Why this priority**: resolve F4 e F5. Só é ativada depois da aprovação de P6.

**Independent Test**: com um CSV sintético do 07.13 sem filtro, cada linha da matriz vira a situação
esperada.

**Acceptance Scenarios**:

1. **Given** um pedido presente, com todos os `Q` zerados, sem subpedido e com algo entregue, **When** a
   importação termina, **Then** ele fica Concluído, com o "Já entrou" do relatório.
2. **Given** um pedido presente, com todos os `Q` zerados, sem entrega nem subpedido e com tudo anulado,
   **When** a importação termina, **Then** ele fica Anulado.
3. **Given** um item zerado com subpedido, integral ou parcial, **When** a importação termina, **Then**
   o pedido fica "Saldo encerrado com subpedido", nunca Anulado.
4. **Given** um pedido só com itens `T`, **Then** ele fica "Controle por valor". **Given** um pedido
   misto, **Then** a situação dos `Q` ganha "quanto aos itens por quantidade".
5. **Given** um pedido presente cujo item antes conhecido sumiu, sem saldo positivo em `Q`, **Then** ele
   fica "Situação final não confirmada", e a linha mostra "Item ausente do relatório" com a última
   posição e a data.
6. **Given** um pedido presente numa importação completa aceita e ausente na seguinte, **When** ela
   termina, **Then** ele fica Excluído do SCPI, com a data da detecção, e nada é apagado.
7. **Given** um CSV enviado à mão, mesmo com `--forcar`, **When** um pedido não vem nele, **Then** isso
   não o torna Excluído.
8. **Given** um pedido ausente antes da primeira posição completa, **When** a importação completa não o
   traz, **Then** ele continua "Situação final não confirmada".
9. **Given** um pedido que volta ao relatório, **When** a importação termina, **Then** um evento de
   retorno é gravado, e a volta não conta como "sumido".
10. **Given** um item que some, um pedido inteiro que some, uma volta e um arquivo rejeitado, **Then**
    cada caso segue o corte de F12 sobre os itens antes presentes.
11. **Given** um aumento do "Já entrou" que zera o saldo, **When** a importação termina, **Then** ele é
    explicado, ou trava, pelas regras de qualquer aumento.
12. **Given** um pedido com saldo, **When** o usuário o abre, **Then** saldos, reservas e oferta de
    recebimento são os de hoje.

---

### User Story 5 - Entrada de fora num pedido zerado (Priority: P3)

Uma entrada feita direto no SCPI num pedido com zero comprovado e sem recebimento aberto só é
registrada, sem reserva e sem trava nova (D5, P3). A requisição de um pedido ainda desconhecido fica
pendente e é revisitada.

**Why this priority**: evita travas que não protegem nada e entradas perdidas por ordem de execução.
Na prática, a exceção D5 depende do modo completo; a revisita vale nos dois modos.

**Independent Test**: no ciclo diário completo (extração das entradas e depois importação de pedidos),
cobrir os dois casos de P3: o pedido já zerado antes da entrada e o pedido que ainda mostrava saldo
quando a entrada foi conciliada.

**Acceptance Scenarios**:

1. **Given** um pedido presente na posição oficial mais recente já aceita, com zero comprovado em todos
   os itens e sem recebimento aberto (conferido na mesma transação), **When** a conciliação acha uma
   entrada de fora, **Then** ela é registrada uma vez, aparece em Entregas e na linha do tempo, sem
   reserva e sem trava nova.
2. **Given** um pedido cuja última posição aceita ainda mostra saldo, ou com recebimento aberto, ou com
   posição inconclusiva, **When** a conciliação acha uma entrada de fora, **Then** vale a proteção da
   spec 014, inclusive a tentativa de ligar a um recebimento existente. A conciliação não antecipa a
   importação seguinte.
3. **Given** um pedido ausente do relatório, ou com saldo livre zerado só por reservas, ou com conclusão
   deduzida, **When** chega uma entrada de fora, **Then** isso não basta para D5, e vale o cenário 2.
4. **Given** uma trava `FORA_DO_CENTRAL` já aberta quando chega a posição zerada, **Then** a trava
   continua, com o destrave vigente (com motivo).
5. **Given** a mesma requisição em duas extrações, **When** as duas são conciliadas, **Then** ela é
   registrada uma vez só.
6. **Given** uma requisição com número de pedido, de um pedido ainda desconhecido, **When** uma
   importação aceita do mesmo exercício cria esse pedido, **Then** a requisição já extraída é revisitada
   logo depois, no mesmo ciclo diário, mesmo fora da janela de 9 dias.
7. **Given** uma requisição que continua sem vínculo, **Then** ela segue a retenção de 60 dias.
8. **Given** um aumento do "Já entrou" sem explicação própria, **Then** a regra de explicação não muda
   por causa de D5.

### Edge Cases

- **Pedido recriado na virada do exercício** (spec 014 F13): dois pedidos independentes. Com um ano
  selecionado, busca e contagens ficam nele; com "Todos os exercícios", aparecem os dois.
- **"A importação nunca toca outro exercício"** vale para a rotina diária. O CSV manual com
  `--exercicio` continua como na spec 014 (F13) e nunca prova exclusão.
- **Entrada de fora com data errada** (fora do período da extração): continua sem registro. A diferença
  aparece como "Quantidade no SCPI sem entrega identificada no Central".
- **Entrada sem número de pedido**: não se liga a pedido nenhum e não aparece no histórico.
- **Item com controle por valor** (`T`): aparece com os valores do SCPI e não conta no recebido pelo
  Central nem na conclusão deduzida.
- **Material fora do cadastro ou oculto**: o item aparece com o código e sem nome; o estoque segue a
  regra de P4.
- **Excluído com recebimento aberto**: o recebimento continua bloqueado como na spec 014 e aparece em
  "Com recebimento aberto".

## Requirements *(mandatory)*

### Functional Requirements

**Lista de pedidos**

- **FR-001**: A lista MUST oferecer os filtros Com saldo (padrão, como em US1.2), Com recebimento
  aberto, Travados, Concluídos (inclui a conclusão deduzida), Anulados ou excluídos e Todos. "Travados"
  e "Com recebimento aberto" consultam a condição mesmo quando ela coexiste com outra situação. O plano
  diz em quais filtros entram "Saldo encerrado com subpedido", "Controle por valor" e "Situação final
  não confirmada", sem mudar a matriz.
- **FR-002**: A lista MUST oferecer o filtro de exercício, com o atual por padrão, e a opção "Todos os
  exercícios". Com um ano selecionado, busca e contagens ficam nele.
- **FR-003**: A busca MUST casar também a NF dos recebimentos em **qualquer estado** e das entradas de
  fora ligadas: número inteiro, por igualdade, depois de tirar os zeros à esquerda nas duas origens. NF
  vazia não casa. Cada pedido aparece uma vez.
- **FR-004**: Com o resultado do filtro atual vazio, a lista MUST dizer quantos pedidos de outras
  situações casam a busca. "Todos" MUST estar a um clique, preservando o termo e o exercício, também
  quando o filtro atual acha outro pedido com a mesma NF.
- **FR-005**: A lista, a página e a linha do tempo MUST mostrar a situação pela matriz, com a origem da
  classificação.
- **FR-006**: A lista MUST ter a coluna "Última entrega": a maior data entre os recebimentos lançados e
  as requisições externas ligadas ao pedido, inclusive as ambíguas por item; sem entrega, "Sem entrega
  identificada". "% entregue" fica fora desta spec.

**Pedido**

- **FR-007**: O pedido MUST mostrar por item: material, pedido, anulado, subpedido, já entrou (SCPI, com
  a data da posição), recebido pelo Central, última entrada, saldo do SCPI, reservado, saldo livre,
  estoque atual e situação. O item ausente do relatório mostra "Item ausente do relatório", a última
  posição e a data.
- **FR-008**: "Recebido pelo Central" MUST somar só os itens dos recebimentos lançados.
- **FR-009**: O estoque MUST seguir P4:
  - o código comprado é preservado, e o de/para é resolvido antes de consultar o estoque;
  - o canônico cadastrado, visível e com posição mostra o saldo e a data, mesmo com o original oculto;
  - canônico oculto, ausente ou sem posição mostra "Estoque indisponível";
  - sem par, vale a mesma regra para o original;
  - zero com posição conhecida aparece como 0, com a data.
- **FR-010**: O quadro Entregas MUST ter uma linha por recebimento lançado e por requisição externa
  distinta. A do Central usa a data do recebimento; a externa, a `DATAE` e a NF da requisição ligada
  ("Sem NF" se vazia). Ordem de exibição e desempate são definidos no plano.
- **FR-011**: A última entrada do item MUST ser a maior data entre as entregas atribuíveis a ele. A
  entrada externa só é atribuível quando o código está num item só. Com o código em mais de um item, ela
  aparece como "Item do pedido não identificado", com os números dos candidatos, e não muda a última
  entrada de nenhum.
- **FR-012**: A diferença entre o "Já entrou" e as entregas identificadas:
  - quando é maior que zero, o pedido MUST mostrá-la como "Quantidade no SCPI sem entrega identificada
    no Central";
  - quando há entrada ambígua, MUST mostrá-la só no total do código e unidade, se forem comparáveis;
  - quando as entregas passam do "Já entrou", MUST mostrar a data da posição e sinalizar a divergência.

  Nenhuma diferença gera NF, data ou entrega.
- **FR-013**: O pedido MUST abrir em qualquer situação e só oferecer recebimento onde a spec 014 já
  oferece. O servidor recusa recebimento de pedido de exercício anterior.

**Situação e classificação**

- **FR-014**: A situação MUST seguir a matriz, na ordem, nos dois modos. A conclusão deduzida MUST seguir
  a regra de P2 inteira.
- **FR-015**: Quando a situação calculada de um pedido mudar depois de uma importação ou de um
  recebimento, o sistema MUST gravar o evento de classificação (anterior, nova, data e importação). Isso
  inclui "Conclusão confirmada pelo SCPI", "Classificação revista" e a retirada da conclusão deduzida
  quando o pedido volta com saldo.

**Linha do tempo**

- **FR-016**: O pedido MUST mostrar os eventos da tabela "Fontes dos eventos", em ordem estável, o mais
  recente em cima.
- **FR-017**: A partir da implantação, MUST ser gravado na mesma transação da operação que o causa:
  - a primeira aparição do pedido;
  - a posição inicial e cada mudança por campo de cada item (quantidade, anulado, subpedido, já entrou,
    saldo);
  - cada saída e volta à importação;
  - cada alteração e cada cancelamento de recebimento.

  Nada disso é apagado. Repetir uma importação sem mudança não gera evento, e importação rejeitada não
  publica nada.
- **FR-018**: Acima de 100 eventos, MUST mostrar os 100 mais recentes e dar acesso aos demais em blocos
  de até 100, sem carregar o histórico inteiro na primeira abertura.
- **FR-019**: Para pedidos e recebimentos legados, MUST mostrar só fatos datados e dizer desde quando a
  cobertura vale.

**Importação (modo completo)**

- **FR-020**: A importação MUST trazer o 07.13 sem "Apenas com saldo a entregar", com a leitura tudo ou
  nada e a conferência de `QTDFALTA` também nos itens zerados. Ela só é ativada depois da aprovação de
  P6.
- **FR-021**: Cada importação MUST ficar identificada como completa (a extração automática homologada,
  com exercício e filtro conhecidos) ou não (CSV enviado). Só a sequência de importações completas
  aceitas MUST originar "Excluído do SCPI". Ausência em CSV enviado nunca prova exclusão, nem com
  `--forcar`.
- **FR-022**: O corte contra relatório cortado MUST continuar como em F12. Pedido ou item que volta não
  conta como sumido.
- **FR-023**: A importação MUST continuar sem gravar nada no pedido do SCPI. A fonte nunca é o 01.08.03.

**Entradas de fora do Central**

- **FR-024**: Para D5, a conciliação MUST usar a posição oficial mais recente já aceita no instante do
  vínculo. Com o pedido presente nela, zero comprovado em todos os itens e sem recebimento aberto
  (conferido na mesma transação), a entrada é registrada sem reserva e sem trava nova. Nos demais casos,
  inclusive ausência, saldo livre zerado por reservas ou conclusão deduzida, a spec 014 não muda.
- **FR-025**: Uma trava `FORA_DO_CENTRAL` já aberta MUST continuar até o destrave vigente. D5 só decide a
  criação de uma trava nova.
- **FR-026**: A mesma requisição externa MUST ser registrada uma vez só, em qualquer número de
  extrações.
- **FR-027**: A requisição com número de pedido de um pedido desconhecido MUST ficar pendente de vínculo.
  Depois de cada importação aceita do mesmo exercício, as pendentes ainda retidas cujo pedido passou a
  existir MUST ser revisitadas, inclusive no mesmo ciclo diário e fora da janela de 9 dias. As que
  continuam sem vínculo seguem a retenção de 60 dias.

**Acesso**

- **FR-028**: As telas MUST continuar com a permissão de receber compras. Rota nova entra na tabela de
  rotas no mesmo PR, e o acesso direto é testado com e sem a permissão.

### Key Entities *(include if feature involves data)*

- **Pedido de compra** (existe): ganha a importação da primeira aparição. A situação é calculada pela
  matriz.
- **Importação de pedidos** (existe): ganha a marca de completa ou não (FR-021).
- **Registro de mudança de item** (novo): item, importação, campo, antes, depois, e a posição inicial.
  Só cresce.
- **Registro de transição do pedido** (novo): pedido ou item, importação, transição (saiu, voltou, item
  ausente, excluído). Só cresce.
- **Registro de classificação** (novo): pedido, situação anterior e nova, origem, data e importação ou
  recebimento que a causou. Só cresce.
- **Registro de alteração de recebimento** (novo): recebimento, versão, instante, autor, tipo (alterado,
  cancelado). Só cresce.
- **Requisição externa pendente de vínculo** (existe como requisição lida): passa a ser revisitada depois
  de cada importação aceita (FR-027).
- **Recebimento, entrada de fora, trava, tentativa e conferência** (existem): fontes de eventos e
  entregas. A entrada de fora ganha o caso "sem reserva e sem trava" (FR-024).
- **Material** (existe): fonte do estoque e da data da atualização.

## Aprovação do 07.13 sem filtro (P6)

O texto integral está em `decisoes.md`, P6. Para ativar, são precisos dois registros: o **responsável
técnico** registra a medição, e o **responsável de Compras** que opera o SCPI confirma a cobertura
funcional e o Log.

1. **Amostra**:
   - o exercício corrente inteiro, em três ciclos diários distintos, com pelo menos um dia útil em que a
     importação de estoque roda;
   - registrar os pedidos, os itens, as linhas e o tamanho do arquivo;
   - conferir no SCPI 30 pedidos distintos (ou todos, se houver menos), cobrindo saldo positivo, entrega
     integral, anulação, entrega com anulação, subpedido, `T` e misto;
   - a categoria que não existir é registrada e coberta por teste sintético, com a origem identificada.
2. **Integridade e ausência de escrita**:
   - chaves e quantidades batem nos pedidos conferidos;
   - os itens zerados conhecidos estão presentes;
   - as validações passam no arquivo inteiro;
   - o Log não mostra nenhuma alteração atribuível à extração;
   - o corte continua ativo;
   - sem evidência suficiente, a fonte fica pendente.
3. **Janela**:
   - nos três ciclos, a geração termina em até 5 min e todas as etapas terminam com sucesso;
   - medir a geração, o download, o processamento, a gravação e o total;
   - depois da rotina, tem de sobrar tempo até as 17h para repetir uma importação completa de pedidos
     (a maior duração observada, mais 30 min).
4. **Resultado**:
   - registrar as datas, os volumes, os tempos, os casos e a decisão;
   - qualquer falha deixa a spec em **modo filtrado**: a US4 sai e D5 segue a regra restrita de P3;
   - uma aprovação futura exige medir de novo o critério que falhou e confirmar o ciclo completo.

## Success Criteria *(mandatory)*

### Measurable Outcomes

Na lista, SC-001 e SC-002 excluem apenas pedidos compostos exclusivamente por serviços do grupo
800 do SCPI e sem pendência (trava aberta ou recebimento aberto: com pendência, o pedido continua
na lista). Pedidos mistos permanecem visíveis, com os serviços em texto secundário no detalhe
e no recebimento. A importação e o histórico continuam incluindo todos os pedidos.

- **SC-001**: Com "Todos" e o exercício selecionado, 100% dos pedidos aparecem na lista. No modo completo,
  são todos os pedidos do exercício no SCPI; no modo filtrado, todos os que o Central conhece.
- **SC-002**: Um pedido é achado pela NF de qualquer recebimento seu com no máximo um clique em "Todos"
  depois da busca, sem redigitar o termo.
- **SC-003** (modo completo): depois de uma importação aceita, o "Já entrou" de 100% dos itens bate, por
  exercício, pedido e item, com o mesmo arquivo, na precisão do relatório.
- **SC-004**: O usuário responde "quando chegou cada entrega identificada deste pedido e qual o estoque
  na última atualização" sem sair da página.
- **SC-005**: Nos ciclos de P6, a rotina diária termina antes das 17h, **com sucesso** em todas as
  etapas, e sobra a janela de repetição de P6.3. Uma importação que falha não conta.
- **SC-006**: Comparando antes e depois, com os mesmos dados e o mesmo instante, nenhum pedido com saldo
  muda de situação, de saldo livre ou de oferta de recebimento por causa desta spec.
- **SC-007** (P7): p95 ≤ 2,0 s por operação, medido da requisição HTTP autenticada até a resposta
  completa, em ambiente equivalente ao de implantação. As operações, medidas separadamente:
  - lista padrão;
  - busca por NF repetida entre fornecedores;
  - busca sem resultado no filtro atual, que exige a contagem nas outras situações;
  - primeira abertura de um pedido com pelo menos 5.000 eventos, devolvendo os 100 mais recentes;
  - abertura do bloco seguinte de até 100 eventos.

  A medição usa o volume do fim do exercício (ou uma base igual ou maior), 5 usuários simultâneos e
  pelo menos 100 respostas por operação, depois de aquecer. Cada operação tem de passar sozinha, sem
  erros e sem perder nem duplicar pedidos ou eventos.

## Assumptions

- As entregas de antes do Central ficam só somadas no "Já entrou" (D4).
- Exportar para planilha, prazo de entrega, "% entregue" e relatórios gerenciais ficam fora.
- Entrega em PRs empilhados. Entre um PR e outro, vale o modo filtrado.
  1. **PR 1**: US1 e US2 no modo filtrado, com a conclusão deduzida (P2), a busca por NF e a "Última
     entrega".
  2. **PR 2**: US3, com os registros novos desde a implantação (mudança de item, transição,
     classificação e alteração de recebimento).
  3. **PR 3**: US5 (D5 e a revisita das pendentes) e a marca de importação completa. A revisita vale já
     no modo filtrado.
  4. **PR 4**: US4 e a ativação do 07.13 sem filtro, só depois da aprovação de P6.
