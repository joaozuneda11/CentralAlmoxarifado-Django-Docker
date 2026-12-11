# Feature Specification: Histórico dos pedidos de compra

**Feature Branch**: `claude/project-thread-e9ymp2` (a partir de `develop`)

**Created**: 2026-12-11 · **Revisada**: 2026-12-11, incorporando o parecer de revisão

**Status**: Draft, com aprovação parcial. As decisões marcadas **[PENDENTE Pn]** precisam do usuário
antes do plano das partes que dependem delas.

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

O texto que o parecer sugeriu entrou como requisito só onde não contém decisão de produto. Onde
contém, ele aparece como opção de uma decisão pendente.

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
- **Validação do 07.13 sem filtro no SCPI real** (F8). O protocolo está mais abaixo. Ela decide em qual
  modo de operação a spec é entregue.

## Modos de operação (B2)

A spec funciona em dois modos. O **modo filtrado** vale do primeiro PR até a validação do 07.13. Ele
continua valendo para sempre se a validação falhar.

| | Modo completo (07.13 sem filtro validado) | Modo filtrado (fonte atual) |
|---|---|---|
| Pedido entregue entre duas importações (F5) | Aparece | Continua invisível |
| Pedido que some do relatório | **Excluído do SCPI** | **Situação final não confirmada**, salvo conclusão deduzida (P2) |
| Números finais do item | Os do SCPI | Os da última posição com saldo, com a data dessa posição |
| Concluído, Anulado, Subpedido | Pela matriz, com os campos do relatório | Só a **conclusão deduzida** (P2); Anulado, Subpedido e Excluído não existem |
| Eventos de encerramento e retorno (US3) | Da importação | Só "saiu da importação" e "voltou à importação", sem causa |
| D5 (US5) | Vale com a posição completa (P3) | Vale só para pedido cuja última posição conhecida é zerada, o que neste modo quase não acontece |
| SC-001 | Todos os pedidos do exercício no SCPI | Só os pedidos que o Central já conhece |
| SC-003 e parte de SC-005 | Valem | Não se aplicam |

A US1, a US2 e a US3 são entregues e homologadas no modo filtrado. A US4 só existe no modo completo.

## Matriz de situações (B1, B3)

A situação é calculada e nunca guardada. Lista, página e linha do tempo usam a mesma regra. Sempre que
a situação aparece, ela mostra também a **origem da classificação**: "posição do SCPI de dd/mm" ou
"deduzida pelos recebimentos".

**Modo completo.** Campos de cada item no relatório aceito: `QTD`, `QTDANU`, `QTDENT`, `QTDPEDIDA` e
`QTDFALTA`.

| Situação | Prova | Estado |
|---|---|---|
| Com saldo (e as de hoje: disponível, travado, precisa de conferência) | Algum item `Q` com `QTDFALTA > 0` | Definida |
| Concluído | Pedido presente, todo item `Q` com `QTDFALTA = 0` e `QTDENT > 0` em algum item | Definida |
| Anulado | Pedido presente, todo item `Q` com `QTDFALTA = 0`, `QTDENT = 0` e `QTDPEDIDA = 0` | Definida |
| Saldo esgotado por subpedido (integral ou parcial) | `QTDPEDIDA > 0` em item zerado | **[PENDENTE P1]** |
| Pedido só com itens `T` | Sem item `Q` | **[PENDENTE P1]** |
| Item que some com o pedido ainda presente | Item ausente e pedido presente | **[PENDENTE P1]** |
| Excluído do SCPI | Ausente de uma importação aceita **e identificada como completa** para o exercício | Definida, mas a prova por upload é **[PENDENTE P1]** |
| De outro exercício | Exercício diferente do corrente | Definida |

Um pedido com entrega e anulação parciais (algo entrou e o resto foi anulado) é **Concluído**, e o
anulado aparece no item.

**Modo filtrado.**

| Situação | Prova | Estado |
|---|---|---|
| Com saldo | Como hoje | Definida |
| Conclusão deduzida | Cobertura integral de cada item aplicável pelos recebimentos lançados (regra abaixo) | **[PENDENTE P2]** |
| Situação final não confirmada | Ausente sem conclusão deduzida | Definida |

Regra de cobertura proposta pelo parecer, a confirmar em P2. A conclusão só é deduzida quando, para
**cada** item `Q` do pedido:
- a soma dos recebimentos lançados desse item cobre `QTD − QTDANU − QTDENT` da última posição
  conhecida;
- a comparação é feita item a item e na unidade do item, nunca pelo total do pedido, para que excesso
  num item não encubra falta em outro;
- o "Já entrou" não é somado aos recebimentos, para a mesma entrega não contar duas vezes;
- não há recebimento aberto;
- entrada externa, subpedido e entregas de antes do Central não contam.

## Fontes dos eventos da linha do tempo (B5)

| Evento | Origem | Instante | Identidade | Antes da implantação |
|---|---|---|---|---|
| Visto pela primeira vez | Importação que criou o pedido (registro novo) | Início da importação | Pedido | Não: o pedido legado mostra "visto desde antes de dd/mm" (data da implantação) |
| Posição inicial e mudança do SCPI por item | Registro novo, gravado pela importação | Início da importação | Item, campo | Não |
| Saiu, voltou, concluído, anulado, excluído | Registro novo de transição | Início da importação | Pedido | Não; o legado só mostra o `ausente_desde` atual |
| Recebimento preparado | `Recebimento.preparado_em` | Gravado | Recebimento | Sim |
| Recebimento alterado | Registro novo por alteração (F10) | Gravado | Recebimento, versão | Só a última alteração, marcada como tal |
| Recebimento cancelado | Registro novo; no legado, o estado e o motivo | Gravado; no legado, sem instante próprio | Recebimento | Parcial |
| Lançado (robô ou à mão), em verificação, erro, liberado | `TentativaEntrada`, `lancado_em`, `via` | Gravado | Tentativa | Sim |
| Veredito da conferência (o primeiro conclusivo e cada mudança) | `ConferenciaRecebimento` | `criada_em` | Conferência | Sim |
| Entrada de fora do Central | Requisição ligada | `DATAE` (só a data) | Requisição | Sim, se ligada |
| Travado e destravado | `TravaPedido` | `criada_em`, `destravada_em` | Trava | Sim |

A partir da implantação, cada transição prometida é preservada no momento em que acontece, inclusive o
fechamento e a reabertura. O estado atual continua calculado.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Achar e abrir um pedido já concluído (Priority: P1)

Quem cuida das compras procura um pedido que já foi entregue por inteiro e o encontra na lista com a
situação certa e a origem dela. A busca aceita o número, o fornecedor, o código de material ou a NF.

**Why this priority**: é a queixa do usuário: o pedido some.

**Independent Test**: no modo filtrado, um pedido que saiu da última importação aparece no filtro
"Todos" e é achado pela NF de um dos seus recebimentos lançados.

**Acceptance Scenarios**:

1. **Given** um pedido que saiu da última importação, **When** o usuário escolhe "Todos", **Then** ele
   aparece com a situação da matriz e a origem da classificação.
2. **Given** o filtro padrão, **When** o usuário abre a lista, **Then** ela mostra, no exercício
   selecionado, os pedidos presentes com item elegível segundo F2 e os pedidos com recebimento aberto,
   como hoje.
3. **Given** um recebimento com a NF 1234, **When** o usuário busca "001234" ou "1234", **Then** o
   pedido aparece. **When** busca "12345", **Then** esse pedido não aparece.
4. **Given** uma entrada de fora com a NF 5678, **When** o usuário busca "5678", **Then** o pedido
   aparece. **Given** uma entrada de fora sem NF, **Then** ela não casa por NF.
5. **Given** dois fornecedores com a mesma NF, **When** o usuário a busca, **Then** os dois pedidos
   aparecem, cada um uma vez só.
6. **Given** um filtro diferente de "Todos" e nenhum resultado, **When** outras situações casam a busca,
   **Then** a lista diz quantas, e trocar para "Todos" preserva o exercício e o termo buscado.
7. **Given** um pedido de exercício anterior, **When** o usuário escolhe esse exercício, **Then** o
   pedido aparece e abre, e o servidor recusa um recebimento novo.
8. **Given** um pedido travado e zerado, ou um excluído com recebimento aberto, **When** o usuário usa
   os filtros "Travados" ou "Com recebimento aberto", **Then** o pedido aparece neles, mesmo com outra
   situação.

---

### User Story 2 - Ver o que foi pedido, o que entrou e o estoque de hoje (Priority: P1)

No pedido, cada item mostra o que foi pedido, o que foi anulado, o que já entrou segundo o SCPI, o que o
Central recebeu, a última entrada e o estoque atual. Um quadro de entregas lista cada entrega
identificada.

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
   **Then** nenhuma quantidade é duplicada nem rateada sem regra. A forma de mostrar é **[PENDENTE P4]**.
6. **Given** um item cujo "Já entrou" é maior que as entregas identificadas, **When** o usuário abre o
   pedido, **Then** a diferença aparece como "Quantidade no SCPI sem entrega identificada no Central",
   sem NF, sem data e sem entrega fictícia.
7. **Given** entregas identificadas acima do último "Já entrou", **When** o usuário abre o pedido,
   **Then** a página mostra a data da posição do SCPI e sinaliza a divergência.
8. **Given** um material com par de/para, **When** o usuário abre o pedido, **Then** o estoque é o do
   código canônico, com esse código e a data da atualização. A linha comprada mantém o código
   original. Estoque zero e estoque indisponível aparecem de formas diferentes.
9. **Given** uma entrada de fora posterior ao último lançamento do Central, **When** o usuário abre o
   pedido, **Then** a última entrada é a dela.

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
5. **Given** um pedido legado, **When** o usuário abre o pedido, **Then** só aparecem fatos datados, e a
   linha do tempo diz desde quando a cobertura vale.
6. **Given** eventos no mesmo dia em que uma das fontes só tem a data (`DATAE`), **When** a lista é
   montada, **Then** a ordem segue uma regra fixa e estável, a definir no plano.
7. **Given** 100 eventos, **Then** todos aparecem. **Given** 101, **Then** aparecem os 100 mais
   recentes, e o restante se abre uma vez, em ordem estável, sem carregar tudo de uma vez.

---

### User Story 4 - Pedido concluído com os números finais do SCPI (Priority: P2, só no modo completo)

A importação passa a trazer os pedidos e itens zerados. O "Já entrou" e o anulado finais vêm do SCPI, e
a situação segue a matriz do modo completo.

**Why this priority**: resolve F4 e F5. Depende da validação do 07.13 (F8).

**Independent Test**: com um CSV sintético do 07.13 sem filtro, cada linha definida da matriz vira a
situação esperada.

**Acceptance Scenarios**:

1. **Given** um pedido presente, todo zerado e com algo entregue, **When** a importação termina,
   **Then** ele fica Concluído, com o "Já entrou" do relatório.
2. **Given** um pedido presente, todo zerado, sem nada entregue e sem subpedido, **When** a importação
   termina, **Then** ele fica Anulado.
3. **Given** um item zerado só por subpedido, **When** a importação termina, **Then** a situação é a
   decidida em P1. O pedido **não** é classificado como Anulado.
4. **Given** um pedido que estava presente e não vem numa importação aceita e completa, **When** ela
   termina, **Then** ele fica Excluído do SCPI e nada é apagado.
5. **Given** um pedido ausente antes da mudança de fonte, **When** a importação completa não o traz,
   **Then** ele continua "Situação final não confirmada", porque falta evidência.
6. **Given** um pedido que volta ao relatório, **When** a importação termina, **Then** um evento de
   retorno é gravado, e a volta não conta como "sumido".
7. **Given** um item que some, um pedido inteiro que some, uma volta e um arquivo rejeitado, **Then**
   cada caso segue a regra do corte (F12) sobre os itens antes presentes.
8. **Given** um aumento do "Já entrou" que zera o saldo, **When** a importação termina, **Then** ele é
   explicado, ou trava, pelas regras de qualquer aumento.
9. **Given** um pedido com saldo, **When** o usuário o abre, **Then** saldos, reservas e oferta de
   recebimento são os de hoje.

---

### User Story 5 - Entrada de fora num pedido zerado (Priority: P3)

Uma entrada feita direto no SCPI num pedido zerado no SCPI e sem recebimento aberto só é registrada,
sem trava (D5).

**Why this priority**: evita travas que não protegem nada. Na prática, depende do modo completo.

**Independent Test**: no ciclo diário completo (extração das entradas e depois importação de pedidos),
um pedido zerado e sem recebimento aberto recebe uma entrada de fora, e nenhuma trava nova é criada.

**Acceptance Scenarios**:

1. **Given** um pedido cuja posição que autoriza D5 é zerada e sem recebimento aberto, **When** a
   conciliação acha uma entrada de fora, **Then** a entrada é registrada sem trava. Qual posição
   autoriza D5 e se a entrada reserva saldo são **[PENDENTE P3]**.
2. **Given** um pedido com saldo, ou com recebimento aberto, **When** a conciliação acha uma entrada de
   fora, **Then** o comportamento da spec 014 não muda.
3. **Given** a mesma requisição em duas extrações, **When** as duas são conciliadas, **Then** ela é
   registrada uma vez só.
4. **Given** um pedido desconhecido na extração que aparece já zerado na importação seguinte, **When**
   o ciclo continua, **Then** a requisição é revisitada como decidido em P3. A janela de 9 dias não
   garante a nova passagem.
5. **Given** uma trava `FORA_DO_CENTRAL` já aberta quando chega a posição zerada, **Then** o
   tratamento é o decidido em P3.

### Edge Cases

- **Pedido recriado na virada do exercício** (spec 014 F13): são dois pedidos independentes. Toda busca
  respeita o exercício selecionado. Uma opção "Todos os exercícios" é **[PENDENTE P5]**.
- **"A importação nunca toca outro exercício"** vale para a rotina diária. O CSV manual com
  `--exercicio` continua como na spec 014 (F13).
- **Entrada de fora com data errada** (fora do período da extração): continua sem registro. A diferença
  aparece como "Quantidade no SCPI sem entrega identificada no Central".
- **Entrada sem número de pedido**: não se liga a pedido nenhum e não aparece no histórico.
- **Item com controle por valor** (`T`): aparece com os números do SCPI e não conta no recebido pelo
  Central. A situação do pedido só com itens `T` depende de P1.
- **Material fora do cadastro ou oculto**: o item aparece com o código e sem nome. O estoque fica
  "indisponível". A precedência entre o código original e o canônico, quando um deles está oculto, é
  **[PENDENTE P4]**.
- **Excluído com recebimento aberto**: o recebimento continua bloqueado como na spec 014.

## Requirements *(mandatory)*

### Functional Requirements

**Lista de pedidos**

- **FR-001**: A lista MUST oferecer os filtros Com saldo (padrão, como em US1.2), Com recebimento
  aberto, Travados, Concluídos, Anulados ou excluídos e Todos. "Travados" e "Com recebimento aberto"
  consultam a condição mesmo quando ela coexiste com outra situação.
- **FR-002**: A lista MUST oferecer o filtro de exercício, com o atual por padrão. Busca e contagens
  respeitam o exercício selecionado.
- **FR-003**: A busca MUST casar também a NF dos recebimentos e das entradas de fora: número inteiro, por
  igualdade, depois de tirar os zeros à esquerda. NF vazia não casa. Cada pedido aparece uma vez. Quais
  estados de recebimento entram na busca é **[PENDENTE P4]**.
- **FR-004**: Com um filtro diferente de "Todos" e nenhum resultado, a lista MUST dizer quantos pedidos
  de outras situações casam a busca. Trocar para "Todos" preserva o exercício e o termo.
- **FR-005**: A lista, a página e a linha do tempo MUST mostrar a situação pela mesma regra (a matriz),
  com a origem da classificação. Se "Conclusão deduzida" entra no filtro "Concluídos" é
  **[PENDENTE P2]**.
- **FR-006**: As colunas "% entregue" e "Última entrega" na lista são **[PENDENTE P4]**.

**Pedido**

- **FR-007**: O pedido MUST mostrar por item: material, pedido, anulado, subpedido, já entrou (SCPI, com
  a data da posição), recebido pelo Central, última entrada, saldo do SCPI, reservado, saldo livre,
  estoque atual (código e data da atualização) e situação.
- **FR-008**: "Recebido pelo Central" MUST somar só os itens dos recebimentos lançados.
- **FR-009**: O estoque MUST ser o do código canônico quando houver par de/para, mostrando o código e a
  data da atualização, e distinguir zero de indisponível. A linha comprada mantém o código original.
- **FR-010**: O quadro Entregas MUST ter uma linha por recebimento lançado e por requisição externa
  distinta. A do Central usa a data do recebimento; a externa usa a `DATAE` e a NF da requisição ligada
  ("Sem NF" se vazia). A ordem de exibição e o desempate são definidos no plano.
- **FR-011**: A última entrada do item MUST ser a maior data entre as entregas atribuíveis a ele. A
  entrada externa só é atribuível quando o código está num item só; com o código em mais de um item,
  vale P4.
- **FR-012**: Quando o "Já entrou" for maior que as entregas identificadas, o pedido MUST mostrar a
  diferença como "Quantidade no SCPI sem entrega identificada no Central". Quando for menor, MUST
  mostrar a data da posição e sinalizar a divergência. Nenhuma diferença gera NF, data ou entrega.
- **FR-013**: O pedido MUST abrir em qualquer situação e só oferecer recebimento onde a spec 014 já
  oferece. O servidor recusa recebimento de pedido de exercício anterior.

**Linha do tempo**

- **FR-014**: O pedido MUST mostrar os eventos da tabela "Fontes dos eventos", em ordem estável, o mais
  recente em cima.
- **FR-015**: A partir da implantação, MUST ser gravado na mesma transação da operação que o causa:
  a primeira aparição do pedido, a posição inicial e cada mudança por campo de cada item (quantidade,
  anulado, subpedido, já entrou, saldo), cada saída e volta à importação, cada alteração e cada
  cancelamento de recebimento. Nada disso é apagado. Repetir uma importação sem mudança não gera
  evento, e importação rejeitada não publica nada.
- **FR-016**: Acima de 100 eventos, MUST mostrar os 100 mais recentes e dar acesso aos demais, sem
  carregar o histórico inteiro na primeira abertura.
- **FR-017**: Para pedidos e recebimentos legados, MUST mostrar só fatos datados e dizer desde quando a
  cobertura vale.

**Importação (modo completo)**

- **FR-018**: A importação MUST trazer o 07.13 sem "Apenas com saldo a entregar", com a leitura tudo ou
  nada e a conferência de `QTDFALTA` também nos itens zerados.
- **FR-019**: Só uma importação aceita **e identificada como completa** para o exercício MUST originar
  "Excluído do SCPI". Ausência anterior à mudança de fonte mantém "Situação final não confirmada". A
  regra para o CSV manual, que pode ter o filtro antigo, é **[PENDENTE P1]**.
- **FR-020**: O corte contra relatório cortado MUST continuar como em F12 (mais de 20% dos itens antes
  presentes, com pelo menos 10). Pedido ou item que volta não conta como sumido.
- **FR-021**: A importação MUST continuar sem gravar nada no pedido do SCPI. A fonte nunca é o 01.08.03.

**Entradas de fora do Central**

- **FR-022**: A entrada de fora num pedido zerado e sem recebimento aberto MUST ser registrada sem trava
  (D5). A posição que autoriza, a reserva, a trava já aberta e a revisita da requisição sem vínculo são
  **[PENDENTE P3]**. Nos demais casos, a spec 014 não muda.
- **FR-023**: A mesma requisição externa MUST ser registrada uma vez só, em qualquer número de
  extrações.

**Acesso**

- **FR-024**: As telas MUST continuar com a permissão de receber compras. Rota nova entra na tabela de
  rotas no mesmo PR, e o acesso direto é testado com e sem a permissão.

### Key Entities *(include if feature involves data)*

- **Pedido de compra** (existe): ganha a importação da primeira aparição. A situação é calculada pela
  matriz.
- **Registro de mudança de item** (novo): item, importação, campo, antes, depois, e a posição inicial.
  Só cresce.
- **Registro de transição do pedido** (novo): pedido, importação, transição (saiu, voltou, completa ou
  filtrada). Só cresce.
- **Registro de alteração de recebimento** (novo): recebimento, versão, instante, autor, tipo
  (alterado, cancelado). Só cresce.
- **Recebimento, entrada de fora, trava, tentativa e conferência** (existem): fontes de eventos e
  entregas, sem mudança.
- **Material** (existe): fonte do estoque e da data da atualização.

## Validação do 07.13 sem filtro (F8)

A fonte é aprovada depois de conferir no SCPI real:
- as colunas, o exercício e a cobertura dos itens zerados;
- as quantidades (`QTDFALTA` nos itens zerados);
- que o Log do pedido não mostra nenhuma alteração.

Também é preciso medir:
- linhas, tamanho, tempo de geração (que hoje tem limite de 5 min, F14), download, processamento e
  gravação;
- a rotina diária completa, com volume representativo, junto com o estoque e com margem para uma nova
  tentativa.

A amostra, a margem exigida e quem registra a aprovação são **[PENDENTE P6]**. Se a validação falhar, a
US4 sai, a US5 fica restrita ao modo filtrado e valem as linhas "Modo filtrado" de toda esta spec.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Com o filtro "Todos" e o exercício selecionado, 100% dos pedidos aparecem na lista: no
  modo completo, todos os pedidos do exercício no SCPI; no modo filtrado, todos os que o Central
  conhece.
- **SC-002**: Um pedido é achado pela NF de qualquer recebimento lançado. Se isso vale com o filtro
  padrão ou depois de um clique em "Todos" é **[PENDENTE P4]**.
- **SC-003** (modo completo): depois de uma importação aceita, o "Já entrou" de 100% dos itens bate,
  por exercício, pedido e item, com o mesmo arquivo, na precisão do relatório.
- **SC-004**: O usuário responde "quando chegou cada entrega identificada deste pedido e qual o estoque
  na última atualização" sem sair da página.
- **SC-005**: A rotina diária termina antes das 17h, **com sucesso** em todas as etapas. Uma importação
  que falha não conta. No modo completo, a medição inclui o relatório sem filtro.
- **SC-006**: Comparando antes e depois, com os mesmos dados e o mesmo instante, nenhum pedido com saldo
  muda de situação, de saldo livre ou de oferta de recebimento por causa desta spec.
- **SC-007**: A lista e a primeira abertura do pedido respondem em até **[PENDENTE P7]** (o parecer
  propõe p95 ≤ 2 s) com volume de fim de exercício, inclusive busca por NF repetida e histórico com
  milhares de eventos.

## Decisões pendentes

Nenhuma delas está assumida nesta spec. Cada uma diz o que depende dela.

- **P1 (Q1). Situações não definidas na matriz.** Que situação mostrar para:
  - o saldo esgotado por subpedido, integral ou parcial;
  - o pedido misto;
  - o pedido só com itens `T`;
  - o item que some com o pedido presente.

  Também falta decidir que evidência autoriza "Excluído do SCPI", inclusive no CSV enviado.
  *Bloqueia*: US4.3, US4.4, FR-019.
- **P2 (Q2). Conclusão deduzida no modo filtrado.**
  - Adotar a regra de cobertura proposta?
  - Ela entra no filtro "Concluídos"?
  - Se uma importação posterior a contradisser, que situação e que evento aparecem?
  - Vale já para o primeiro PR, mesmo que a validação aprove o modo completo depois?

  *Bloqueia*: a situação dos ausentes na US1 e FR-005.
- **P3 (Q3). D5 no ciclo diário.**
  - Qual posição de saldo autoriza D5: a última importação ou só uma importação posterior à extração?
  - A entrada registrada sem trava reserva saldo?
  - O que acontece com a trava `FORA_DO_CENTRAL` já aberta quando chega a posição zerada?
  - Quando revisitar a requisição de um pedido recém-descoberto?

  *Bloqueia*: US5, FR-022.
- **P4 (Q4). Apresentação.**
  - A busca por NF inclui recebimentos preparados e cancelados?
  - Como mostrar a entrada externa sem item único?
  - Qual a precedência de código oculto no estoque?
  - As colunas "% entregue" e "Última entrega" entram? Se entrarem, falta a fórmula, o denominador
    zero, os itens `T` e as unidades.
  - O SC-002 aceita um clique a mais?

  *Bloqueia*: US2.5, FR-003, FR-006, FR-011, SC-002.
- **P5. "Todos os exercícios".** A busca precisa achar o mesmo número em dois exercícios numa mesma
  consulta? *Bloqueia*: edge case da virada.
- **P6 (Q5). Aprovação da fonte.** Qual a amostra real, a margem operacional e quem registra a
  aprovação do 07.13? *Bloqueia*: US4 e o modo completo.
- **P7. Meta de desempenho.** Aprovar ou ajustar o p95 de 2 s. *Bloqueia*: SC-007.

## Assumptions

- As entregas de antes do Central ficam só somadas no "Já entrou" (D4).
- Exportar para planilha, prazo de entrega e relatórios gerenciais ficam fora.
- Entrega em PRs empilhados:
  1. US1 e US2 no modo filtrado, depois de P2 e P4;
  2. US3, com os registros novos desde a implantação;
  3. US4 e US5, depois da validação do 07.13 e de P1, P3 e P6.

  Entre um PR e outro, vale o modo filtrado.
