# Contrato: página do pedido de compra (PR 1)

Rota `compras:pedido` (`/painel/compras/pedidos/<pk>/`), `GET`, permissão `contas.receber_compras`.
Abre o pedido em **qualquer situação** e de qualquer exercício (FR-013). O botão de receber só aparece
onde a spec 014 já o oferece; a rota `compras:receber` recusa o pedido de outro exercício (teste novo).

## Topo (redesenho de 2026-12-14)

O topo responde à pergunta do estado sem rolar. É um bloco tonal (`pedido-topo`) com o único `h1` da
página; o cabeçalho padrão do layout (`pagina-cabecalho`) não aparece, só o "Voltar aos pedidos".

- **Identidade**: o rótulo "Pedido de compra" e o número em mono, grande, no `h1`; ao lado do número o
  selo da situação (`_situacao.html`, com o sufixo do pedido misto) e o da disponibilidade
  (`_estado.html`) só quando o estado não é "Disponível" (disponível, os botões de receber já
  respondem); abaixo, o fornecedor (código em mono e nome).
- **Canto direito**: "Pedido de dd/mm/aaaa" (sem "Exercício": o usuário pediu a remoção) e, se o pedido
  está ausente, "Ausente do relatório desde dd/mm/aaaa"; embaixo, "Receber total" e "Receber parcial" quando `pode_receber`.
  A posição do SCPI não fica aqui: vai no grupo No SCPI.
- **Resposta do estado** (um bloco, título em destaque), na ordem:
  - travado: `aviso-erro`, título "Este pedido não aceita recebimento: {recusa}.", cada trava aberta
    ("{motivo} desde dd/mm/aaaa hh:mm. {detalhe}") e o destravamento (abaixo);
  - concluído (situação de conclusão): `aviso-ok`, título com o alcance da prova: "Concluído no SCPI:
    nada a entregar." (na conclusão deduzida, "Conclusão deduzida pelos recebimentos do Central."), com
    "Última entrega em dd/mm/aaaa." quando houver entrega. Nunca afirma que "tudo o que foi pedido
    entrou": a classificação só prova o saldo zerado dos itens por quantidade. Abaixo, uma frase por
    ressalva que se aplicar: (a) algum item com `anulado` > 0, "Parte do pedido foi anulada: N
    item/itens com quantidade anulada."; (b) ao menos um material (não serviço) com `controle` diferente de `Q`,
    "Os itens controlados por valor não entram nesta conclusão." (sem material, não há ressalva de
    valor); (c) conclusão deduzida, "Vale só para as linhas que o Central conhece: o
    relatório do SCPI pode omitir itens que o Central nunca viu."; e, por fim, a frase "Este pedido não
    aceita recebimento: {recusa}." quando houver recusa;
  - outra recusa (ausente, outro exercício, sem saldo…): `aviso-atencao`, título "Este pedido não aceita
    recebimento: {recusa}.";
  - só serviços (nenhum material): `aviso-info`, "Só serviços: não há material para receber pelo
    Central." e "Os números abaixo são os do SCPI." (com o grupo Central presente, por reserva de serviço
    de um recebimento antigo: "Os números abaixo são os do SCPI; no Central, só a reserva de um
    recebimento preparado antes desta regra.");
  - disponível: nenhum bloco (os botões respondem).
  - "Precisa de conferência" continua como aviso à parte, com o texto de hoje.
- **Destravar** (no bloco do travado): para quem tem `contas.operar_automacoes`, um "Destravar…"
  recolhido (`details`) com o campo "Motivo do destravamento" (obrigatório, até 300) que posta em
  `automacoes:destravar_pedido` com `origem=pedido`; com essa origem, a view volta ao detalhe do pedido
  (sem ela, à aba Entradas, como hoje). Quem não tem a permissão lê "Quem destrava é a Gestão." e
  nenhum formulário. A permissão da rota e o serviço `destravar_pedido` não mudam.
- **Balanço**: dois grupos lado a lado (um embaixo do outro até 1024px), "No SCPI · posição de dd/mm
  hh:mm" (a última importação aceita do exercício; "—" sem importação) em neutro e "No Central" em azul
  tonal, três indicadores cada, rótulos fixos:

  | Grupo | Indicador | Com 1 material | Com 2 ou mais materiais |
  |---|---|---|---|
  | SCPI | Pedido | quantidade e unidade | "M itens" |
  | SCPI | Já entrou | quantidade | "N de M itens" com `ja_entrou` > 0 |
  | SCPI | Saldo a entregar | `saldo_scpi` | "N de M itens" com saldo do SCPI > 0 |
  | Central | Recebido | recebido pelo Central | "N de M itens" com recebido > 0 |
  | Central | Reservado | reservado | "N de M itens" com reservado > 0 |
  | Central | Livre para receber | saldo livre | "N de M itens" com saldo livre > 0 |

  M conta só os materiais (serviço é o código `800.`); "e K serviços" vai de nota em Pedido. Notas:
  Recebido, "última entrega dd/mm" (a mais recente das Entregas); Reservado, o rótulo e o estado do
  único recebimento aberto ou "K recebimentos abertos" com os de erro e em verificação; Livre para
  receber, "não aceita recebimento agora" quando há saldo livre e não `pode_receber`. "Livre para
  receber" fica em azul cheio só com `pode_receber`. O modo quantidade exige o único material por
  quantidade (`Q`); com o único material por valor, a contagem. Só com serviços: o SCPI conta
  serviços ("N serviços", "N de M serviços") e o grupo Central não aparece.

  **Item ausente no balanço** (o 07.13 filtrado tira o item quando o saldo zera): os números guardados
  são da última posição, não da de hoje. O item ausente conta em M e em Pedido e Já entrou, mas não em
  Saldo a entregar nem em Livre para receber; no modo quantidade, esses dois mostram "—" com a nota
  "ausente do relatório desde dd/mm". Com o pedido inteiro ausente, o grupo diz "No SCPI · última
  posição de dd/mm" (a data da última posição do pedido), não a da última importação. "Livre para
  receber" conta só o item sem motivo de indisponibilidade (o mesmo que a tabela destaca).

## Itens (FR-007)

Uma linha por material, na ordem e numeração original do SCPI. Os serviços (código `800.`) ficam num
`details` "Serviços (K) · só no SCPI, não se recebem pelo Central" depois dos materiais, aberto quando
não há material; cada serviço numa linha `texto-secundario texto-pequeno` com "Serviço · " e as
colunas Pedido, Já entrou e Saldo. O serviço nunca se recebe pelo Central, nem no formulário nem no
servidor: `regras.disponibilidade` o recusa com o motivo "é um serviço: o Central não recebe serviços"
(qualquer controle, cadastro ou saldo), o que vale no formulário do recebimento (parcial e total), em
`preparar_recebimento` e em `editar_recebimento` (que recusa serviço novo). Um recebimento já preparado
com serviço continua cancelável e o robô o lança como preparado; editá-lo **preserva** o serviço
gravado, como todo item gravado que hoje está indisponível (`servicos.itens_preservados_na_edicao`,
pelo mesmo `motivo` do formulário: veja R4 da spec 014): mesma linha, mesma quantidade e mesma reserva.
O formulário de edição o mostra sem campo, com "Gravado quando podia ser recebido; hoje: <motivo>.
Mantido como está. Para retirar, cancele o recebimento."; o servidor recusa outra quantidade para ele
(erro no campo do item) e ele conta para o "ao menos um item" (um recebimento só de itens preservados
salva a edição); só o cancelamento o retira.
O formulário de edição reenvia o que mostrou (`edicao_marcada=1` e, por item mostrado sem campo,
`preservado-<id>`), e o servidor confronta com o estado de agora, dentro da trava, para a edição nunca
apagar nem manter o que a pessoa não viu: item mostrado sem campo que voltou a poder ser recebido
("voltou a poder ser recebido desde que a página abriu; confira a quantidade e salve de novo": a
recusa o mostra editável, marcado e com a quantidade gravada) e item oferecido como editável que ficou
indisponível e veio desmarcado ("ficou indisponível desde que a página abriu e não pode ser retirado
pela edição; para retirá-lo, cancele o recebimento"). Nada muda, nem a versão. Sem as marcas (chamada
direta ao serviço), vale só o estado de agora.
Com item preservado, a **NF e a data do recebimento não mudam pela edição** (o servidor compara a NF
normalizada, como a `chave_nf`): recusa em `nf` e `data_recebimento` com "Um item deste recebimento
ficou indisponível; a NF e a data não mudam pela edição. Para mudá-las, cancele o recebimento e
prepare outro.", sem mudar nada; o formulário mostra isso como dica embaixo dos dois campos, sem
desabilitá-los (a regra é a do servidor). Observação e itens disponíveis continuam editáveis.
Um recebimento assim ainda reserva o serviço: o número do Reservado continua só dos materiais, e a nota
do indicador acrescenta "e N serviço(s) reservado(s)"; no pedido só de serviços, o grupo Central
aparece, só com o Reservado (N serviços) e o recebimento, enquanto houver reserva em serviço. O serviço ausente continua na lista e em K, com a nota "Item ausente do
relatório desde dd/mm/aaaa; os números são os da última posição", como o material ausente.

As colunas vêm em dois grupos com cabeçalho de grupo (`<colgroup>` declarados, 2 + 4 + 3, e
`th scope="colgroup"`). O título do cartão, "Itens (N)", é o `h2#titulo-itens` que a `section` referencia e
mora na célula vazia da linha dos grupos, à esquerda das abas (acima da tabela só quando não há
material); até 1024px ele volta para cima da lista. São **nove colunas**:

| Grupo | Coluna | Fonte | Nota |
|---|---|---|---|
| — | Item | número do item | mono |
| — | Material | código (mono, negrito) e nome do cadastro, os dois **botões que copiam** | o código comprado nunca é trocado; original oculto sem nome; avisos embaixo, sempre visíveis: "Controle por valor", o motivo da indisponibilidade (aviso âmbar), "Precisa de conferência", "Item ausente do relatório desde dd/mm/aaaa; os números são os da última posição, de dd/mm/aaaa" |
| No SCPI | Pedido | `quantidade` e unidade ("100 UN") | notas "N anulados" e "subpedido N" quando diferentes de zero |
| No SCPI | Já entrou | `ja_entrou` | nota "posição de dd/mm/aaaa" só no item ausente (a do pedido está no grupo No SCPI) |
| No SCPI | Saldo | `saldo_scpi` | |
| No SCPI | Estoque | R7: quantidade e unidade ("12 UN", sem "·") ou "Estoque indisponível" | notas "estoque pelo código X" (o código consultado pelo de/para) e "estoque de dd/mm" (só quando a data da linha difere da comum); a data comum a todos os materiais vai na aba do grupo ("No SCPI · estoque em dd/mm") e no rótulo da célula |
| No Central | Recebido | `recebido_central` (FR-008) | traço no item por valor; nota "Última entrega do item em dd/mm/aaaa" (`ResumoItem.ultima_entrada`, que conta também a entrada de fora atribuída ao item), **também com 0 recebido pelo Central** |
| No Central | Reservado | `reservado` | |
| No Central | Saldo livre | `saldo_livre` em `<strong>` | destacado quando `pode_receber`; traço no item por valor |

Não há coluna "Última entrega": a data é a nota do Recebido.

**Notas em dica.** A segunda linha das células de **valor** (as notas acima) não ocupa linha: a `td` leva
`data-dica` com as notas separadas por "; " (o balão do `interface/js/dica.js`, ao pairar e ao focar, só
acima de 1024px, sem `title` nativo), o valor fica sublinhado (pontilhado) e focável (`tabindex="0"`,
`aria-describedby` para as notas) e cada nota está também no DOM, uma `cel-nota` com `id`, escondida na
tabela larga para o leitor de tela. Até 1024px, sem mouse, as `cel-nota` voltam a ser a segunda linha
visível (o código de "estoque pelo código" em mono) e a dica não vale. Não entram no padrão: os avisos do Material
(ressalvas e "Controle por valor"), sempre visíveis.

**Material.** Na tabela larga (acima de 1024px) e com JavaScript, o código e o nome ficam numa linha só,
com reticências no nome; só quando o nome está de fato cortado a linha ganha a `data-dica` com o texto
inteiro (e o toque no nome abre a dica e também copia). Até 1024px, e sem JavaScript, o nome quebra e
aparece inteiro. Clicar no código copia o código, clicar no nome copia o nome (`navigator.clipboard` em
contexto seguro; `textarea` e `execCommand` na produção em HTTP), com o retorno "Código copiado" ou "Nome
copiado" num `role="status"` e num chip visível.

"Disponível" deixa de aparecer por linha (o estado do pedido responde); "Precisa de conferência" no
item vira aviso do material. Até 1024px cada item é um bloco com o material em cima e dois sub-blocos,
No SCPI e No Central, com o rótulo de cada valor (`data-rotulo`); o Central tem o Recebido na largura do
sub-bloco e, embaixo, Reservado e Saldo livre. Até 640px cada sub-bloco é uma faixa com os valores lado
a lado, com rótulos curtos (`data-curto`: "Estoque", "Livre") e a data comum do estoque no nome da faixa
("No SCPI · estoque em dd/mm"); o Recebido ocupa duas colunas da faixa do Central.

## Recebimentos e o que veio de fora

Abaixo dos itens, lado a lado (um embaixo do outro até 1024px), só quando houver:

- **Central · Recebimentos em andamento**: os recebimentos que não estão `LANCADO` nem `CANCELADO`
  (preparado, com erro, em lançamento, em verificação), com o link `RC-…`, o selo (`_status.html`), a NF,
  a data e quem preparou; os cancelados num `details` "Cancelados (K)". O lançado não aparece aqui: está
  em Entregas, com o link.
- **SCPI · O que o SCPI tem e o Central não**: as entradas feitas direto no SCPI (requisição, data,
  códigos e quantidades; "Reserva o saldo até uma importação de pedidos a refletir." só na que reserva,
  nunca na `sem_reserva`) e as diferenças para o SCPI (FR-012, abaixo).

Com o pedido concluído, Entregas vem antes de Itens.

## Entregas (FR-010, FR-011)

Uma linha por recebimento `LANCADO` e por requisição externa distinta ligada ao pedido, ordenada por
data de entrada decrescente; no mesmo dia, Central antes de fora, depois pelo rótulo `RC-…` ou número da
requisição.

| Coluna | Central | Fora do Central |
|---|---|---|
| Data | `data_recebimento` | `DATAE` |
| Origem | etiqueta "Central" e o link do `RC-…` | etiqueta "SCPI", "Fora do Central" e o número da requisição |
| NF | a NF | a NF da requisição; vazia → "Sem NF" |
| Materiais | código, unidade, quantidade, item | idem; o código em mais de um item vira "Item do pedido não identificado (itens 1 e 3)" |

Sem nenhuma: a frase "Nenhuma entrega identificada no Central.", em texto secundário, sem o estado vazio. O recebimento cancelado não aparece em Entregas
(aparece na linha do tempo, PR 2).

## Diferenças para o SCPI (FR-012)

No cartão do SCPI, só quando houver. Valem para todos os itens, **serviços incluídos** (o serviço só
existe no SCPI: a diferença é justamente o que o SCPI tem e o Central não):
- por item, sem ambiguidade: "Quantidade no SCPI sem entrega identificada no Central: 40 UN (item 2)";
- com entrada ambígua: só o total do código e da unidade, se as unidades dos itens forem iguais **e** a unidade da entrada externa for conhecida e igual a elas; senão, nenhuma diferença para esse código;
- entregas acima do "Já entrou": "As entregas identificadas passam do 'Já entrou' da posição de dd/mm
  (item 2: 110 contra 100)", sinalizado como aviso.

Nenhuma diferença vira linha de Entregas, NF ou data.

## O que continua igual

A linha do tempo (estrutura, `data-evento`, "Ver eventos anteriores"), o botão de receber e o texto da recusa.
