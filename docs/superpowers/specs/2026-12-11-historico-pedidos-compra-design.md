# Histórico dos pedidos de compra: material para o `speckit.specify`

Brainstorming com o usuário em 2026-12-11, antes da spec (que será a 016). Nada aqui foi implementado.

Marcas: **D** = decisão do usuário; **C** = escolha do Claude, que o usuário pode corrigir; **L** =
lacuna a fechar antes ou durante a spec.

## 1. Intenção

Hoje, na área Compras (`/painel/compras/`), o pedido de compra some da lista quando é entregue por
inteiro e as entradas são lançadas. O usuário quer abrir **qualquer** pedido, inclusive o já atendido
totalmente, e ver o histórico completo dele (D1):

- as datas dos recebimentos;
- os materiais;
- as quantidades do pedido;
- o estoque atual de cada material.

### Por que some hoje (verificado no código)

1. **Nada é apagado.** `PedidoCompra`, `ItemPedidoCompra`, `Recebimento` e as entradas ficam no banco,
   e `compras:pedido` ainda abre pelo endereço.
2. A lista (`compras.views.pedidos`) só mostra pedidos do **exercício corrente** com item disponível
   (saldo > 0, presente, `Q`, no cadastro) **ou** recebimento aberto.
3. A importação usa o 07.13 com **"Apenas com saldo a entregar"** (spec 014, R3). O pedido que zera
   para de vir e ganha `ausente_desde`, e o estado vira "Ausente da última importação". O relatório não
   diz se ele foi entregue, anulado ou excluído.
4. O `ja_entrou` e o `saldo_scpi` do item ficam **congelados** na última importação em que ainda havia
   saldo: o pedido concluído não mostra a última entrega.
5. Na virada do ano, todos os pedidos do exercício anterior saem da lista.
6. As requisições oficiais de entrada sem ligação são apagadas depois de 60 dias (`compras/limpeza.py`).
   As ligadas a um recebimento, a uma conferência ou a uma `EntradaForaDoCentral` ficam.

## 2. Objetivos, fora do escopo e o que seria fracasso

**Objetivos**
- O pedido concluído continua achável na lista, com a situação certa: Concluído, Anulado, Excluído do
  SCPI, e não um "Ausente" genérico.
- O pedido mostra, por item, o pedido, o anulado, o que já entrou **segundo o SCPI**, o que o Central
  recebeu, a data da última entrada e o estoque atual do material.
- O pedido tem uma **linha do tempo** com tudo o que aconteceu com ele (D2, opção C).
- A lista busca também pelo **número da NF** (D3).

**Fora do escopo**
- Receber, editar ou cancelar recebimento de pedido concluído ou de outro exercício: as regras da spec
  014 não mudam.
- Reconstruir o passado: a linha do tempo das mudanças do SCPI só começa na primeira importação depois
  da entrega (ver 4.3). Recebimentos, travas, conferências e entradas fora do Central já têm data e
  entram desde o começo.
- Carregar as entregas de antes do Central (anteriores ao marco), com data e NF (D4).
- Exportar para planilha e relatórios gerenciais (prazo de entrega, fornecedor que atrasa).

**Seria fracasso, mesmo funcionando**
- A importação nova gravar algo no pedido do SCPI (o motivo de o 01.08.03 ser proibido, spec 014 F10).
- A importação ficar tão lenta que a rotina diária das 07:15 passe da janela estável do SCPI (7h–17h).
- Um pedido com saldo ser oferecido para recebimento de forma diferente da de hoje, ou a proteção
  dos 20% e a explicação do "Já entrou" (spec 014, R19) ficarem mais frouxas.

## 3. Abordagens consideradas

| | O que é | Prós | Contras |
|---|---|---|---|
| A | Só tela: filtro "Concluídos/Todos", colunas novas e quadro de entregas a partir do que o banco já guarda | Um PR, sem tocar no robô | O "Já entrou" final não existe; entregue e anulado se confundem |
| **B** | A + importar o 07.13 **sem** o filtro de saldo | O SCPI diz o "Já entrou" e o anulado finais; "Ausente" passa a significar excluído | Relatório nunca testado sem o filtro; muda a importação diária |
| **C** | A + linha do tempo completa do pedido | Responde "o que aconteceu e quando" num lugar só | Precisa guardar as mudanças de cada importação (tabela nova) |

**Escolha do usuário: B + C, mais a busca por NF (D2, D3).** O A está contido no B.

## 4. Desenho

### 4.1 Importação sem o filtro de saldo (B)

- `scpi.relatorios.baixar_pedidos_compra` passa a desmarcar "Apenas com saldo a entregar" (C). Os
  demais campos ficam como estão.
- **L1 (bloqueia o PR da importação):** o usuário roda o 07.13 sem o filtro no SCPI real e confere,
  como em F9 da spec 014: o tempo de geração, o número de linhas, se as colunas são as mesmas, se
  `QTDFALTA = QTD − QTDANU − QTDENT − QTDPEDIDA` vale também nos itens zerados e, pelo Log, que
  **nada é gravado no pedido**. O CSV fica fora do repositório. Se gravar algo ou demorar demais,
  cai-se para o A dentro desta spec (a tela continua, com a situação deduzida).
- `ler_pedidos_compra` continua tudo ou nada; nada muda além de aceitar saldo 0.
- **Situação do pedido, calculada (C):**
  - **Com saldo**: algum item com saldo > 0 (o de hoje: disponível, travado, precisa de conferência).
  - **Concluído**: presente, todo item com saldo 0 e algo entrou.
  - **Anulado**: presente, todo item com saldo 0 e nada entrou (`QTDANU` cobre o pedido).
  - **Excluído do SCPI**: `ausente_desde` preenchido, que agora só acontece quando o pedido some de
    verdade.
  - **De outro exercício**: como hoje, mas visível na lista (ver 4.4).
- **Transição (C):** na primeira importação sem o filtro, os pedidos hoje "ausentes" que voltarem
  perdem o `ausente_desde`, como já acontece com o que reaparece. Os que não voltarem ficam como
  Excluído.
- **Proteções que não mudam:** a regra dos 20% de sumidos continua contando sobre os presentes; com o
  relatório inteiro, o número de presentes sobe e um corte do relatório continua sendo detectado. A
  explicação do "Já entrou" (R19) passa a ver também a última entrega, que hoje escapa: é ganho, mas
  precisa de teste (um aumento que zera o saldo tem de ser explicado como os outros).
- **L2:** o tamanho do relatório sem filtro. Se for muito maior, avaliar o efeito no `atualizar_catalogo`
  (um navegador só, seis passos).

### 4.2 Pedido: itens e entregas (parte do A dentro do B)

Por item, as colunas: material, pedido, anulado, já entrou (SCPI), recebido pelo Central, última
entrada, saldo do SCPI, reservado, saldo livre, **estoque atual** (`Material.estoque`, com a data de
`estoque_em`) e situação.

- "Recebido pelo Central" soma os `ItemRecebimento` dos recebimentos `LANCADO` (C).
- Diferença entre "já entrou" e "recebido pelo Central" é o que entrou por fora: vem das
  `EntradaForaDoCentral` e, quando não há registro, aparece como "entrou fora do Central, sem
  registro" (C). Não é erro, só informação.
- O estoque atual é o do código do item. Se o código tiver par de/para, mostrar o canônico com o
  saldo dele (como na saída avulsa), para não parecer zerado (C).

Quadro **Entregas**, uma linha por NF em ordem de data: data do recebimento, NF, requisição no SCPI,
materiais e quantidades, e se veio pelo Central (com link ao `RC-`) ou por fora.

### 4.3 Linha do tempo (C)

Uma lista em ordem de data, mais recente em cima, no detalhe do pedido. Eventos:

| Evento | De onde vem | Desde quando |
|---|---|---|
| Pedido visto pela primeira vez | importação que o criou (campo novo, `criado_por`) | da migration em diante; antes, a data do pedido |
| Mudança no SCPI (já entrou, anulado, quantidade, saldo) | **tabela nova** gravada pela importação, só com as mudanças | da primeira importação depois da entrega |
| Recebimento preparado, alterado, cancelado | `Recebimento` (`preparado_em`, `alterado_em`, `motivo_cancelamento`) | sempre |
| Lançado no SCPI (robô ou à mão) | `Recebimento.lancado_em`, `via`, `TentativaEntrada` | sempre |
| Em verificação / erro / liberado | `TentativaEntrada`, `ConferenciaRecebimento` | sempre |
| Conferência com veredito | `ConferenciaRecebimento` (só a conclusiva e as que mudaram o veredito, C) | sempre |
| Entrada fora do Central | `EntradaForaDoCentral.visivel_desde` | sempre |
| Travado / destravado | `TravaPedido` | sempre |
| Concluído, anulado, excluído | a importação em que a situação mudou (da tabela nova) | da implantação em diante |

- **Tabela nova (C):** `MudancaItemPedido` (item, importação, campo, valor antes, valor depois). A
  importação grava uma linha por campo que mudou, na mesma transação. Nunca é apagada (é pequena:
  só mudanças). Migration nova, sem regenerar nada.
- A linha do tempo é montada em `compras/historico.py`, puro sobre listas de eventos, com teste.
- Sem paginação de início (um pedido tem poucas dezenas de eventos); se passar de 100, recolhe os mais
  antigos (C).

### 4.4 Lista de pedidos

- Filtro de situação: **Com saldo** (o padrão, igual à lista de hoje), **Com recebimento aberto**,
  **Travados**, **Concluídos**, **Anulados ou excluídos**, **Todos** (C). Os rótulos atuais
  continuam.
- Filtro de exercício, com o atual por padrão e os anteriores que existirem (C).
- **Busca por NF (D3):** o texto da busca também casa `Recebimento.nf` (sem zeros à esquerda, como o
  número é guardado) e `RequisicaoEntradaOficial.nf` das entradas fora do Central. Com o filtro
  padrão "Com saldo", uma busca que só acha pedidos concluídos mostra o aviso "N pedidos concluídos
  têm esta NF" com o link para o filtro Todos (C), para a busca não parecer vazia.
- Colunas novas: **% entregue** (já entrou ÷ (pedido − anulado), dos itens `Q`) e **última entrega**
  (C, sugeridas no brainstorming; o usuário escolheu só a busca por NF entre as extras, então ficam
  como proposta).

### 4.5 Permissões e rotas

- Nenhuma rota nova é obrigatória: tudo cabe em `compras:pedidos` e `compras:pedido`, com a mesma
  permissão `contas.receber_compras` (C). Se a linha do tempo for carregada à parte pelo HTMX, a rota
  nova entra em `REGRAS_POR_ROTA` no mesmo PR.

### 4.6 Entradas lançadas direto no SCPI, sem o Central

Hoje (`compras.conciliacao.conciliar_fora`):

1. Pedido conhecido, requisição acima do marco: vira `EntradaForaDoCentral`, reserva o saldo e trava
   o pedido (`FORA_DO_CENTRAL`). Fica para sempre, ligada à requisição (NF, `DATAE`).
2. Pedido criado e entregue entre duas importações: o Central nunca o viu (o 07.13 só traz o que tem
   saldo); a entrada é ignorada e a requisição some em 60 dias.
3. Entrada abaixo do marco: só aparece somada no "Já entrou".
4. Entrada sem número de pedido ou com data errada: fica de fora; a data errada acaba travando
   `JA_ENTROU` na importação seguinte.

Desenho:
- O B resolve o caso 2: o pedido vem zerado, e a extração diária (9 dias para trás, rodando antes do
  `importar_pedidos_compra`) liga a entrada no dia seguinte.
- **Sem carga das entregas de antes do Central (D4):** o caso 3 continua só no "Já entrou".
- Entregas e linha do tempo usam a `DATAE` e a NF da requisição ligada à `EntradaForaDoCentral`, não
  o `visivel_desde`.
- A diferença entre o "Já entrou" e o que tem registro aparece como "entrou por fora, sem registro".
- **L4 (proposta, aguarda o usuário):** não travar `FORA_DO_CENTRAL` o pedido que já está zerado no
  SCPI e sem recebimento aberto: não há saldo a proteger; a entrada só é registrada. Mexe numa regra
  de segurança da spec 014.

## 5. Entrega em PRs empilhados (C)

1. **Tela com o que já existe**: filtros novos (com a situação deduzida enquanto o B não chega),
   exercício, busca por NF, colunas de item (recebido, última entrada, estoque atual) e quadro
   Entregas. Não depende do L1.
2. **Linha do tempo**: `criado_por`, `MudancaItemPedido`, gravação na importação e o quadro no
   pedido.
3. **Importação sem o filtro**: depois do L1. Muda a situação para a do SCPI e liga a transição.

## 6. O que fica para o construtor

- Desenho fino das telas, seguindo `design-tonal` e `docs/DESIGN.md` (selos com ícone para as novas
  situações; estado nunca só por cor; códigos e NF em `.mono`).
- Índices para a busca por NF.
- Textos de interface.

## 7. Lacunas

- **L1:** teste do 07.13 sem o filtro no SCPI real (bloqueia o PR 3).
- **L2:** tamanho e tempo do relatório sem filtro dentro do `atualizar_catalogo`.
- **L4:** não travar pedido zerado e sem recebimento aberto por entrada de fora (4.6).
- **L3:** "% entregue" e "última entrega" na lista: confirmar com o usuário se entram.
