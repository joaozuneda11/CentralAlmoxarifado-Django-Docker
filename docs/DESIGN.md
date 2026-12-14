# Design do Central Almoxarifado — Tonal

A interface segue o design system **Tonal**: a linguagem visual do Material 3 (superfícies tonais,
contêineres de cor, raios maiores, pílulas, chips e elevação) sobre o CSS do próprio projeto,
escrito à mão, sem biblioteca. O nome vem das superfícies tonais do M3. A skill de estilo é
`.claude/skills/design-tonal/`; este arquivo é a referência normativa e vence a skill onde
discordarem. A troca do Clean para o Tonal é a spec `specs/015-design-system-m3/` (contratos em
`contracts/`, protótipos em `prototipos/`). Continuam as decisões de antes: só tema claro, dois
ritmos, nada de seções de landing page nem *scroll reveal*.

## Arquivos

| Arquivo | O que tem |
|---|---|
| `interface/static/interface/css/fundacao.css` | `@font-face`, tokens (`:root`), reset, tipografia, foco, utilitários e ritmos |
| `interface/static/interface/css/componentes.css` | botões, campos, cartões, selos (com o ícone pelo tom), avisos, tabela, paginação, filtros, passos, materiais, carrinho, vazio, dados, ações |
| `interface/static/interface/css/layouts.css` | layout público, casca do almoxarifado, menu móvel e impressão |
| `interface/templates/interface/_icone.html` | ícones SVG inline (Lucide) |
| `interface/static/interface/fonts/` | Geist, DM Sans e Geist Mono em `.woff2`, com as licenças OFL |
| `pedidos/…/pedidos.css`, `catalogo/…/catalogo.css`, `compras/…/compras.css`, `contas/…/entrar.css` | só o que é próprio de cada app |

Nenhum CSS de app redefine componente comum: se faltar algo, ele entra em `componentes.css`.
Nenhuma cor fora dos tokens: no CSS de tela só `var(--…)` (transparência com
`color-mix(in srgb, var(--token) N%, transparent)`). As cores fixas só aparecem na impressão.

## Tokens

Os valores e o contraste de cada par estão em `specs/015-design-system-m3/contracts/tokens.md`.
`tests/test_contraste_tokens.py` lê o `:root` de `fundacao.css` e confere as combinações abaixo.

### Cores

| Token | Valor | Uso |
|---|---|---|
| `--fundo` | `#FFFFFF` | fundo da página, campos, tabela, cartão |
| `--superficie` | `#F5F6FA` | superfície baixa: passos, linha em hover, linha aberta (a área interna é branca, `--fundo`, como no protótipo do painel) |
| `--superficie-media` | `#EEF0F5` | cartão sutil, aba não selecionada, indicadores, "Seu pedido" |
| `--superficie-alta` | `#E8EAF0` | hover de controle tonal, busca em pílula |
| `--superficie-maxima` | `#E1E4EB` | pressionado, hover do botão suave e do chip |
| `--texto` | `#1A1C21` | texto principal |
| `--texto-secundario` | `#4A4D57` | rótulos, cabeçalho de tabela, segunda linha, apoio |
| `--texto-suave` | `#666975` | datas, dicas, contagens (AA em branco e na `--superficie-media`) |
| `--borda` | `#E2E4EA` | divisórias e contorno decorativo de cartão (nunca o único limite de um controle) |
| `--contorno` | `#7A7D88` | limite de controle: campo, botão de contorno, quantidade, caixa de marcar (3:1) |
| `--destaque` | `#2563EB` | botão cheio, link, foco, barra da aba ativa |
| `--destaque-hover` | `#1D4ED8` | hover do botão cheio |
| `--destaque-texto` | `#FFFFFF` | texto sobre o destaque |
| `--destaque-superficie` | `#DCE6FF` | contêiner tonal azul: selo info, ícone do cartão de opção, hover do botão de texto |
| `--destaque-superficie-texto` | `#0F2A6B` | texto e ícone sobre `--destaque-superficie`; texto da aba ativa |
| `--secundario-superficie` | `#E2E7F3` | botão suave, chip selecionado, item atual do menu, página atual da paginação, opção marcada do dropdown |
| `--secundario-superficie-texto` | `#1B2540` | texto sobre `--secundario-superficie` |
| `--ok-superficie` / `--ok-texto` | `#D8F0DE` / `#1D5E30` | status ok |
| `--aviso-superficie` / `--aviso-texto` | `#FCEBC9` / `#6A4600` | status aviso |
| `--erro-superficie` / `--erro-texto` | `#FBE3E1` / `#8C1D17` | status erro |
| `--erro-forte` | `#B3261E` | borda, rótulo e texto do campo com erro; contorno do botão de perigo |
| `--info-superficie` / `--info-texto` | `--destaque-superficie` / `--destaque-superficie-texto` | status informação |
| `--neutro-superficie` / `--neutro-texto` | `#ECEDF2` / `#4A4D57` | status neutro |

Nenhum gradiente (a máscara que esmaece a lista de abas não é cor).

### Combinações permitidas

Só estas combinações de texto (ou elemento) sobre fundo. Combinação fora da lista não é usada.

| Frente / fundo | Mínimo |
|---|---|
| `--texto` sobre `--fundo`, `--superficie`, `--superficie-media` e `--superficie-alta` | 4,5:1 |
| `--texto-secundario` sobre `--fundo`, `--superficie`, `--superficie-media` e `--superficie-alta` | 4,5:1 |
| `--texto-suave` sobre `--fundo` e sobre `--superficie-media` | 4,5:1 |
| `--destaque` sobre `--fundo` (link) e sobre `--superficie` e `--superficie-media` (rótulo flutuante com foco no passo, botão de texto em "Seu pedido") | 4,5:1 |
| `--destaque-texto` sobre `--destaque` | 4,5:1 |
| `--destaque-superficie-texto` sobre `--destaque-superficie` | 4,5:1 |
| `--secundario-superficie-texto` sobre `--secundario-superficie` | 4,5:1 |
| cada `--*-texto` de status sobre a própria `--*-superficie` | 4,5:1 |
| `--erro-forte` sobre `--fundo` e sobre `--superficie` (rótulo flutuante com erro no passo) | 4,5:1 |
| `--erro-forte` sobre `--superficie-media`, `--superficie-alta` e `--secundario-superficie` (número e nota crítica dos indicadores) | 4,5:1 |
| `--fundo` sobre `--erro-forte` (contador do menu) e sobre `--destaque-superficie-texto` (iniciais da barra do topo) | 4,5:1 |
| `--aviso-texto` sobre `--fundo` e sobre `--superficie` ("Recibo não impresso" na lista) | 4,5:1 |
| `--contorno` sobre `--fundo` e sobre `--superficie` (limite de controle) | 3:1 |

O que vale para `--superficie-alta` vale para as superfícies mais claras (`--superficie`,
`--superficie-media`).

### Combinações proibidas

Reprovam no cálculo (o teste confere que continuam reprovadas):

| Combinação | Contraste | Use em vez disso |
|---|---|---|
| `--destaque` sobre `--destaque-superficie` | 4,14:1 | `--destaque-superficie-texto` |
| `--destaque` sobre `--secundario-superficie` | 4,17:1 | `--secundario-superficie-texto` |
| `--texto-suave` sobre `--secundario-superficie` | 4,41:1 | `--secundario-superficie-texto` |
| `--texto-suave` sobre `--superficie-maxima` | 4,29:1 | `--texto-secundario` |

Sobre um contêiner, o texto usa o `-texto` do próprio contêiner, nunca o texto suave.

### Forma, elevação, espaço e movimento

| Token | Valor | Uso |
|---|---|---|
| `--raio-campo` | 4px | caixa do campo, caixa de marcar |
| `--raio-selo` | 6px | selo |
| `--raio-controle` | 8px | chip, item de lista |
| `--raio-cartao` | 16px | cartão, aviso, aba, painel flutuante |
| `--raio-bloco` | 28px | diálogo; passo, "Seu pedido", gaveta e os blocos tonais públicos (consulta, sucesso) |
| `--raio-pilula` | 100px | botões, botão suave, quantidade, paginação, item do menu |
| `--sombra-cartao` | elevação 1 | hover do botão cheio |
| `--sombra-hover` | hover de cartão clicável | cartão de opção |
| `--sombra-elevada` | elevação 3 | painel flutuante, diálogo, gaveta, dica, botão flutuante |
| `--anel-foco` | 2px de fundo + 2px de destaque | foco (`:focus-visible`) |
| `--transicao` | `0.15s ease` | hover, foco, abrir e fechar |

- **Espaço:** múltiplos de 8 (`--esp-1` = 8px até `--esp-16` = 128px); `--esp-meio` = 4px para
  ajuste fino.
- **Cartão sem sombra:** o cartão é o de contorno do M3 (borda `--borda`); a elevação fica para o
  que flutua.

## Tipografia

- **Geist** 600/700 nos títulos, tracking -0.02em.
- **DM Sans** 400/500/600 no texto, entrelinha 1.6.
- **Geist Mono** 400/500 em CADPRO, Nº, placa, matrícula e requisição (classe `.mono`).
- Rótulo de seção (`.rotulo-secao`): DM Sans 500, 12px, maiúsculas, tracking 0.08em, cor suave.
- Cabeçalho de tabela: DM Sans 500, 13px, em `--texto-secundario`, sem maiúsculas.
- As fontes são servidas do próprio sistema, com `font-display: swap`. Nada de Google Fonts ou
  CDN. Nunca Inter, Roboto, Arial ou system-ui.

## Ritmos

Os mesmos tokens em duas densidades, escolhidas pela classe do `<body>`:

| | `.ritmo-publico` | `.ritmo-almox` |
|---|---|---|
| Corpo | 17px | 15px |
| H1 | `clamp(32px, 5vw, 48px)` | 24px |
| Recheio do cartão | 32px | 24px |
| Entre blocos | 48px | 24px |
| Célula de tabela | 12px/16px | 10px/12px |
| Altura do controle (e área de toque mínima) | 48px | 44px |
| Altura do campo (`--altura-campo`) | 56px (campo flutuante) | a do controle |

## Breakpoints

O CSS não aceita variável em `@media` nem em `@container`, então a escala não é um token: está aqui, e
`tests/test_breakpoints.py` lê todos os CSS e recusa qualquer largura fora dela. Só `px`, sem `em`
nem `rem`. Valor novo exige motivo no PR, e a edição desta tabela e do teste no mesmo PR.

**Viewport (`@media`)**

| Nome | Largura | O que muda |
|---|---|---|
| xs | 480px | celular estreito: diálogo de confirmação com botões em coluna, login com menos recheio, topo público com a conta aberta só com o ícone da marca e do Sair, "Limpar" só com o ✕ |
| sm | 640px | celular: grades de uma coluna, botões de bloco, passos empilhados, paginação compacta, folha em tela cheia, indicadores em 1 coluna, filtros do painel em duas linhas (a situação, e o material com o botão "Filtros"), painel do botão com a largura da barra, blocos tonais com menos recheio e raio de 24px |
| md | 1024px | tablet e abaixo: casca com margem de 16px, abas só com o ícone do estado, indicadores em 2 colunas, dados do recibo abaixo do pedido; entre 641 e 1024px, o número do passo ao lado do título na área interna |
| lg | 1286px | a barra lateral vira o cabeçalho com o botão de menu (largura que o formulário precisa para ter a coluna do pedido ao lado) |

Escreva sempre o par: `max-width: N` para "até N" e `min-width: N+1` para "a partir de", nunca
`min-width: N`, para as duas faixas não valerem juntas na largura exata (481, 641, 1025 e 1287).
Faixa fechada é `(min-width: 641px) and (max-width: 1024px)`. O mesmo número em JavaScript
(`matchMedia`) usa o mesmo valor, com um comentário que aponta para cá (`fila-robo.js`).

**Componente (`@container`)**, a largura do bloco, não a da janela:

| Largura | Uso |
|---|---|
| 480px (481) | bloco de campos da saída em 2 colunas; lista de pedidos do painel: celular (até 480) x tablet (481 a 1040) |
| 768px | bloco de campos da saída em 4 colunas |
| 960px | "Seu pedido" ao lado dos passos (`pedido-grade`); `LARGURA_LADO_A_LADO` do `pedidos.js` é o mesmo número |
| 1040px | lista de pedidos do painel e de autorizações: cartão até 1040px, tabela acima (a tabela tem `min-width: 65rem`, que é 1040px, e as colunas de largura fixa) |

## Vocabulário de classes

Use estes nomes, e nenhum outro para essas funções. A classe que existe continua com o mesmo nome e
a mesma função; renomear exige motivo no PR e o ajuste dos scripts e testes no mesmo PR.

| Função | Classes |
|---|---|
| Ritmo (no `<body>`) | `ritmo-publico`, `ritmo-almox` |
| Texto | `rotulo-secao`, `texto-secundario`, `texto-suave`, `texto-pequeno`, `mono`, `visually-hidden` |
| Pilhas e grades | `pilha`, `pilha-larga`, `grade-2`, `grade-saida` (+ `grade-saida-largo`, duas colunas nas quatro; `grade-saida-linha`, linha toda nas duas; `grade-saida-cheio`, linha toda nas quatro; dentro de `saida-campos`: colunas pela largura do bloco), `linha` |
| Botões | `botao` (pílula) + `botao-primario` (cheio em `--destaque`), `botao-secundario` (contorno em `--contorno`; com as cores `botao-destaque` azul, `botao-perigo` vermelho e `botao-ok` verde), `botao-texto` (sem fundo, hover tonal azul), `botao-icone` (círculo com a área de toque da altura do controle), `botao-bloco` |
| Campos | `campo`, `campo-rotulo` (fixo acima na área interna), `campo-entrada` (contorno `--contorno`, raio de 4px, foco com borda de 2px em azul), `campo-dica`, `campo-erro` (com o ícone de alerta), `campo-com-erro` (borda, rótulo e texto em `--erro-forte`), `campo-check`, `campo-check-caixa`, `grupo-opcoes` (o `fieldset` de opções, com a `legend`), `campo-rotulo-linha`, `campo-nota`, `campo-linha`, `campo-busca`; `campo-flutuante` (rótulo flutuante das telas públicas, `contracts/campos-publicos.md`: o campo contornado de 56px com `placeholder=" "`; o rótulo fica dentro da caixa só com o campo vazio, sem foco e sem erro, e na borda nos demais estados e no navegador sem `:has()`; o exemplo vai no `campo-dica` embaixo, que sai do HTML com erro; `--campo-fundo` é a cor do campo sob o rótulo) |
| Diálogo de confirmação | `dialogo-confirmacao` (`<dialog>` modal, raio de 28px, com `open` no HTML: sem JavaScript fica à vista como aviso), `dialogo-confirmacao-corpo`, `-texto`, `-titulo`, `-acoes`; `data-abrir-dialogo="id"` no botão que o abre (vem `hidden`), `data-fechar-dialogo` no que fecha, como `type="submit" formmethod="dialog"` (fecha também sem JavaScript, sem enviar o formulário; `interface/js/dialogo.js`; o fundo e o Esc também fecham). Foco inicial em `autofocus`: no botão seguro (Cancelar) quando a ação é destrutiva. Usos: "O recibo saiu na impressora?" (`data-apos-imprimir`, aberto pelo `pedidos.js` depois de imprimir) e "Restaurar a regra padrão?" |
| Botão suave | `botao-suave` (tonal, em `--secundario-superficie`, pílula, com ícone; ação secundária) e, dentro de um campo, `com-acao` em volta dele + `acao-campo` (à esquerda da seta do dropdown) |
| Cartões | `cartao` (branco, borda `--borda`, raio de 16px, sem sombra; na área interna, num cartão que não é `pilha`, o aviso, as ações ou a tabela que vêm depois dos dados ou de um aviso ficam a 16px dele), `cartao-titulo`, `cartao-sutil` (`--superficie-media`, sem borda), `cartao-opcao` (o ícone num quadrado tonal de 48px, com a seta `cartao-opcao-seta`) |
| Abas | `abas` (`[data-abas]`, com `data-url`), `abas-lista` (`role="tablist"`), `aba` + `aba-ativa` (`role="tab"`, `data-aba`), `aba-painel` + `aba-painel-ativo` (`role="tabpanel"`, `id="painel-<chave>"`); `interface/js/abas.js`, na base. Pasta: a aba ativa é branca, com a barra azul em cima e o texto tonal, e se funde ao primeiro `cartao` do painel (filho direto, ou primeiro filho do primeiro filho); as outras ficam em `--superficie-media`; os demais cartões ficam soltos embaixo. Estado de cada aba em `selo aba-selo` dentro dela, com o ícone (`alerta`, ou `atualizar` em andamento) em toda largura e o texto em `aba-selo-texto`: na tela larga o texto aparece ao lado do ícone; abaixo de 1024px, só o ícone, e o texto fica para o leitor de tela. Abas que não cabem rolam de lado com encaixe no começo de cada aba, e a borda do lado em que a lista continua esmaece (`data-mais-inicio`/`data-mais-fim`, marcados pelo `abas.js`). Link para outra aba da página: `data-abrir-aba="<chave>"` com `href="?aba=<chave>"`. Sem JavaScript, os painéis ficam empilhados |
| Selos | `selo` + `selo-ok`, `selo-aviso`, `selo-erro`, `selo-info`, `selo-neutro` (ícone pelo tom: ver "Selos") |
| Avisos | `aviso` + `aviso-ok`, `aviso-atencao`, `aviso-erro`, `aviso-info` (contêiner de status com raio de 16px; o ícone vai no markup) |
| Tabela | `tabela-rolagem` (sempre em volta da `tabela`), `tabela`, `tabela-data`, `tabela-vazia`, `celula-marca` (a coluna de marcar: a caixa de 20px num `label` com 44px de toque; a linha com ela fica centrada na vertical; a fila do robô e os itens a receber), `destaque-piscada` (a linha ou o campo que acabou de mudar pisca uma vez); `tabela-caixa` (a lista do painel: contorno `--borda`, raio de 16px, a paginação como rodapé), `cel-principal` e `cel-sub` (linha de apoio de 12,5px em `--texto-suave`: horário, quem recebeu, tipo da saída) |
| Paginação | `paginacao`, `paginacao-resumo`, `paginacao-lista`, `paginacao-link` (pílula), `paginacao-atual` (tonal, em negrito), `paginacao-desativado`, `paginacao-reticencia`, `paginacao-larga`, `paginacao-compacta` |
| Dica flutuante | `dica-flutuante` (contêiner do controle) + `dica-flutuante-texto` (`role="tooltip"`, ligado ao controle por `aria-describedby`; aparece com o cursor, o toque ou o foco, também em botão desabilitado); `dica-flutuante-fim` no contêiner alinha a dica ao fim (borda direita) do controle |
| Filtros | `filtros`, `filtros-campo`, `filtros-acoes`; recolhíveis (`filtros.js`, `form[data-filtros]`, histórico de Automações): `filtros-recolhiveis`, `filtros-barra`, `filtros-busca`, `filtros-alternar` (+ `filtros-contagem`, `filtros-seta`), `filtros-limpar`, `filtros-chips`, `filtros-chip` (chip tonal do filtro ativo), `filtros-painel`, `filtros-grade`, `filtros-periodo` (+ `filtros-periodo-campos`); numa linha só, sempre à vista (`filtros.js`, `form[data-filtros-estado]`, painel de pedidos): `filtros-linha` (o `form`: situação, material e o botão "Filtros"; até 640px a situação ocupa a primeira linha), `filtros-material` (a altura do controle; o único item da barra que encolhe, até 80px), `filtros-menu` (`details[data-menu]`) com `filtros-botao` (o `summary`, `botao botao-secundario` com o ícone `filtro` e `filtros-contagem`, que o `filtros.js` refaz a cada troca; `filtros-botao-ativo` com algum filtro aplicado, em tom secundário), `filtros-menu-painel` (+ `painel-flutuante`, ancorado à barra: 28rem à direita e, até 640px, a largura da barra), `filtros-menu-titulo`, `filtros-menu-grade` (2 colunas, 1 até 640px) e `filtros-menu-acoes` (o "Limpar filtros"); `filtros-enviar` (o "Filtrar", primeiro botão de envio, escondido com JavaScript); a busca em pílula da barra do topo: `busca-cabecalho` + `campo-busca campo-busca-pilula` (48px, `--superficie-alta` sem contorno, branca e elevada no foco), fora do formulário e ligada a ele pelo atributo `form` |
| Indicadores | `indicadores` (`section`, `aria-label`; 4 colunas, 2 até 1024px, 1 até 640px), `indicador` (`--superficie-media`, raio de 16px, `data-indicador`; `--superficie-alta` com o cursor), `indicador-critico` (o número em `--erro-forte`), `indicador-link` (cobre o cartão, primeiro filho; `aria-current="true"` com o filtro aplicado: o cartão em `--secundario-superficie` com o texto dele, contorno `--destaque` e "· filtro aplicado" no rótulo), `indicador-rotulo` (13px), `indicador-numero` (34px), `indicador-notas` + `indicador-nota` (12,5px, com ícone), `indicador-nota-alerta` (`--erro-forte`, com o ícone; como link, acima do link do cartão), `indicador-acao` (acima do link; botões de 32px com área de toque de 44px: primário, `botao-suave` e o desabilitado em `--superficie-alta`), `indicador-texto` (botão de texto escuro com a seta, nunca o azul sobre o tonal), `indicador-dica` (12px, sublinhada, ao lado do botão). Cartão com formulário próprio (o "Lançar no SCPI") nunca fica dentro de outro formulário |
| Controle segmentado | `segmentos` (o `fieldset`, com `legend` escondida; rola de lado se não couber, o que na barra do painel não acontece: acima de 640px ele não encolhe e o material cede espaço), `segmentos-lista` (o bloco de contorno `--contorno`, raio de 8px, com divisórias), `segmento` (o `label`, com o alvo de toque de 44px: um `::after` cobre a borda de cima e de baixo do bloco, e por isso a lista não usa `overflow: hidden`; o raio dos cantos de fora vai no fundo do primeiro e do último segmento), `segmento-entrada` (o rádio, fora do desenho e focável) e `segmento-texto` (a altura do controle; o marcado em `--secundario-superficie`, com o `check`, pelo seletor `.segmento-entrada:checked + .segmento-texto`; o foco desenhado por dentro). Para a escolha única entre poucas opções, de rótulo curto: a situação do painel ("Todas", "Aguardando", "Atendido", "Parcial") |
| Chips em links | `chips-links` (a `ul`) e `chip-link` (o `a`, com o ícone `check` no markup; o atual tem `aria-current` e fica tonal, com o check), para o filtro que vai na URL (o veredito da conferência das saídas e das entradas, o formulário da página Formulários) |
| Menu de ações | `menu-acoes` (`details[data-menu]`, com `interface/js/menus.js`; acima do link que cobre a linha), `menu-acoes-botao` (o `summary`, `botao botao-icone` com `aria-label` e o ícone `kebab`), `menu-acoes-lista`, `menu-acoes-item` (44px), `menu-acoes-acima` (abre para cima: as duas últimas linhas de uma página com 5 ou mais); `tabela-rolagem-curta` na tabela com menos de 5 linhas (reserva embaixo a altura do menu aberto) |
| Botão flutuante | `fab` (`--destaque-superficie`, raio de 16px, `--sombra-elevada`, com `nao-imprimir`); a página ganha `pagina-com-fab` para nada ficar coberto no fim |
| Passos | `passo`, `passo-numero`, `passo-cabecalho`, `passo-corpo` (no tablet da área interna, o número fica ao lado do título e o corpo usa a largura toda) |
| Materiais | `lista-materiais`, `material`, `material-bloqueado`, `material-dados`, `material-titulo` (o nome com o selo ao lado), `material-acao`, `quantidade` (pílula com contorno), `quantidade-campo`, `botao-adicionado` ("Adicionado" por 2 s); adicionar em dois passos (formulários públicos e saída avulsa; o painel do atendimento adiciona direto): `material-abrir` (botão transparente sobre a linha), `material-mais` ("+"), `material-no-pedido` (selo `selo selo-info` com o próprio ícone, com `selo-pulso` por 2 s ao confirmar), `material-qtd`, `material-cancelar`, estado `aberto` no `[data-adicionar]`; com um aberto, as outras linhas recuam; na saída avulsa, o de/para: `material-substitui` e `material-alerta` (aviso compacto dentro da linha; dois ou mais antigos em `material-alerta-lista`) |
| Pedido (formulários de carrinho) | `pedido-layout` (container query), `pedido-grade` (passos + coluna do pedido lado a lado a partir de 960px de largura), `pedido-passos`, `pedido-lado`, `pedido-resumo` (cartão fixo ao rolar, com o botão de envio em `pedido-enviar`), `acoes-final` (o envio do fim do formulário, só quando o pedido está na gaveta), `pedido-enviar-nota` (a frase sob o envio nos formulários públicos); `pagina-larga` no `<body>` alarga o formulário público para 1160px. Nos formulários públicos (escopo `.ritmo-publico`), o passo é um bloco tonal (`--superficie`, raio de 28px) com o número num círculo azul, e "Seu pedido" é tonal (`--superficie-media`), com as linhas em cartões brancos |
| Busca de materiais | `busca-area`, `busca-principal` (campo em destaque), `busca-painel` (`#resultados`, painel no fluxo da página, logo abaixo da busca, em qualquer tela: o cartão do passo cresce com ele, a página rola para a busca subir e a altura é a do cabeçalho e de 5 linhas) |
| Painel flutuante (base) | `painel-flutuante` (casca, raio de 16px e `--sombra-elevada`; estados `aberto` e `fechando`) |
| Dropdown | `dropdown` (envolve o campo), `dropdown-gatilho`, `dropdown-valor`, `dropdown-seta` (`dropdown-seta-campo` no campo digitável), `dropdown-combo`, `dropdown-painel`, `dropdown-lista`, `dropdown-grupo`, `dropdown-opcao`, `dropdown-texto`, `dropdown-check`, `dropdown-sem-opcoes`, `dropdown-vazio`; na árvore, `dropdown-ramo`, `dropdown-filho`, `dropdown-alternar` e a contagem `dropdown-qtd` (`dropdown-qtd-vazia`); montados pelo `dropdown.js` |
| Resultados | `resultados-vazio` ("Nenhum material encontrado."; o painel não tem legenda); `material-info` (linha de baixo do material) |
| Carrinho | `carrinho-cabecalho` e `carrinho-titulo` (o título com o contador), `carrinho-so-gaveta` (só na gaveta), `carrinho-barra-resumo` e `carrinho-barra-pulso` (a barra do celular e o pulso ao mudar), `carrinho-contador` (o número de materiais numa pílula azul ao lado do título, com o texto escondido " materiais"), `carrinho-vazio` (ícone e frase do pedido vazio), `carrinho`, `carrinho-barra` (fixa), `carrinho-gaveta` (`<dialog>` sempre que o pedido cairia embaixo da busca: `data-gaveta` no `<html>`; bloco azul ao lado da busca nos demais casos), `carrinho-lista`, `carrinho-linha`, `carrinho-linha-erro`; nos formulários públicos e na saída avulsa, `carrinho-barra-contagem`, `carrinho-barra-vazia`, `carrinho-acoes-gaveta` e a quantidade em dois passos (`carrinho-qtd-texto`, `carrinho-qtd-area`, `carrinho-confirmar`, `carrinho-cancelar`, `carrinho-remover`; a linha toda é o `material-abrir`; estado `aberto` no `[data-alterar]`) |
| Folha (formulário com lista fixa, spec 006) | `folha-chamada`, `folha` (`<dialog>`: tela cheia abaixo de 640px, painel centrado com rolagem acima), `folha-corpo`, `folha-cabecalho`, `folha-titulo`, `folha-lista` (`<ol>`), `folha-linha` (+ `folha-linha-bloqueada`, `folha-linha-erro`), `folha-material`, `folha-qtd`, `folha-motivo`, `folha-erro`, `folha-acoes`; o resumo de erros é o `resumo-erros` |
| Envio recusado (formulário público) | `resumo-erros` (+ `resumo-erros-titulo`, focável, com link para o campo), `campo-com-erro` + `campo-erro` com ícone embaixo do campo |
| Tela de sucesso | `sucesso-pedido` (com os `data-lembrar-*`), `sucesso-icone` (o check no contêiner ok de 72px), `sucesso-rotulo`, `sucesso-numero` (`.mono`, 44px), `sucesso-resumo`, `sucesso-cartao` (bloco tonal com o destino e os materiais), `sucesso-dados` (`<dl>` de rótulo e valor), `sucesso-itens`, `sucesso-acoes` |
| Página inicial e consulta | `consulta-chamada` (bloco tonal "Já enviou um pedido?"), `opcoes-formulario` + `cartao-opcao` (cartões de contorno em lista, com `cartao-opcao-texto`), `opcoes-separador`, `cartao-opcao-geral`, `inicio-nota`; `consulta-formulario` (bloco tonal com os campos a 20px), `consulta-resultado` |
| Contas (`contas/css/entrar.css`) | login: `entrada-pagina`, `entrada`, `entrada-cartao` (branco, raio de 28px, sem borda), `entrada-cabecalho`, `entrada-rotulo`, `entrada-formulario`, `entrada-nota`; troca de senha: `formulario-conta`; o login bloqueado usa a `recusa` |
| Recibo e atendimento | `recibo-grupo` (linha de grupo da tabela de materiais: "Pedido pelo solicitante" e o selo `selo-info` "Adicionado pelo almoxarifado", só com material acrescentado), `recibo-nota` ("Trocado por …", "No lugar de …"), `atendimento-painel` (+ `atendimento-painel-titulo`; painel de busca da troca e do acréscimo) |
| Vazio | `vazio`, `vazio-titulo` |
| Recusa | `recusa` (bloco tonal em `--superficie`, raio de 28px), `recusa-icone` (círculo neutro de 56px; `recusa-aviso` no bloco o põe no tom de aviso), `recusa-titulo` (o motivo, 20px), `recusa-texto` (17px no público, 15px na área interna); usos: o login bloqueado (`recusa-aviso`), a página só da equipe aberta pelo solicitante e o "Sem acesso" da área interna (`acesso_negado.html` e `403.html`, com o "Voltar ao painel" em `botao-suave`) |
| Dados | `dados` (`<dl>` em grade de rótulo e valor) |
| Tabela empilhada | `tabela-empilhada` (na `tabela`, dentro de `tabela-rolagem`): `num` alinha à direita com algarismos tabulares; até 640px cada linha vira um bloco de duas colunas, com o rótulo de cada valor (`data-rotulo` na `td`, obrigatório) em cima dele em `texto-suave`, o `thead` só para o leitor de tela e `col-larga` ocupando a linha toda; uso: as entregas e os serviços do pedido de compra |
| Pedido de compra (`compras/css/compras.css`) | **Bloco de topo** `pedido-topo` (`header` tonal em `--superficie`, raio `--raio-bloco`; 24px até 640px), com o `h1` dentro (`pedido-topo-rotulo` em maiúsculas espaçadas e `pedido-topo-numero` em `.mono` de 44px, 36px até 640px), `pedido-topo-cabeca`, `pedido-topo-id`, `pedido-topo-linha`, `pedido-estado` (os selos ao lado do número), `pedido-fornecedor`, `pedido-topo-lado` (à direita mesmo quando quebra de linha; o `pedido-meta-bloco` junta a `pedido-meta`, `<dl>` com a data do pedido, e as `pedido-meta-nota`, e embaixo vêm as ações; até 640px os botões ocupam a largura toda) e `pedido-resposta` (um `aviso` cujo título `pedido-resposta-titulo`, de 20px, responde ao estado; o destravar fica nele, recolhido em `pedido-destravar`). **Grupos de fonte** `pedido-fontes` (duas colunas, uma até 1024px) com uma `fonte` por origem: `fonte-rotulo` (o `h2` com o ícone e `fonte-quando`) e os `indicadores` em 3 colunas (1 até 640px, em linha); `fonte-scpi` em neutro (indicador em `--fundo`) e `fonte-central` em azul tonal (`--destaque-superficie` com o `-texto` dele), com `indicador-forte` em `--destaque` cheio só no "Livre para receber" de um pedido que aceita recebimento; `indicador-de` é o "de N" menor ao lado do número. **Etiqueta de origem** `fonte-etiqueta` + `fonte-etiqueta-scpi` (`--superficie-media`) ou `fonte-etiqueta-central` (`--destaque-superficie`), sempre com o ícone e a palavra, nunca só a cor; `cartao-fonte` é o cartão que abre com ela; `pedido-lados` põe os dois cartões lado a lado (um até 1024px), `lista-recebimentos` lista os recebimentos. **Colunas agrupadas** `tabela-itens` com a linha `tabela-grupos` no `thead` (`th scope="colgroup"` com `grupo grupo-scpi` ou `grupo grupo-central`, o ícone e o nome) e `inicio-grupo` (filete de 2px) na primeira coluna de cada grupo; `lado-central` marca as células do Central, `col-livre`/`livre-receber` a do saldo livre (tonal só quando o item pode ser recebido), `cel-sub` a segunda linha, `th-sub` o complemento menor do cabeçalho, na mesma linha (a data comum do estoque, na aba "No SCPI", como no `::before` do celular); o título do cartão (`h2#titulo-itens`, `itens-titulo`) fica na célula vazia da linha dos grupos, na altura das abas, e acompanha a rolagem horizontal da tabela (`sticky`); as sete colunas de valores têm a mesma largura (6,25rem, a de uma data com o respiro de 10px da tabela; No Central tem três: Recebido, Reservado e Saldo livre) e o material fica com o resto, numa linha só na tabela larga, com JavaScript (o código e o nome são o `copiavel`, abaixo, o nome com reticências e a `data-dica` com o texto inteiro só quando há corte; até 1024px e sem JavaScript o nome quebra e aparece inteiro) e `cel-excecao` a ressalva do item (ícone `alerta` e texto em `--aviso-texto`, sempre inteira, embaixo da linha do material). As notas das células de valores (anulado, subpedido, posição do item ausente, data do estoque, estoque pelo outro código, última entrega) não têm linha própria: seguem o padrão **Nota em dica**, da linha Dica abaixo. Até 1024px cada item vira um bloco: o título volta ao fluxo, em cima da lista (o cabeçalho de colunas só fica para o leitor de tela); o material em cima e os dois lados em caixas tonais (o nome "No SCPI"/"No Central" pelo `::before`/`::after` da linha, numa linha da grade que cresce com ele, e o fundo nas próprias células, sem altura fixa), com o `data-rotulo` de cada valor, o Recebido na largura do lado e Reservado e Saldo livre embaixo; até 640px os lados ficam um embaixo do outro, cada um numa faixa de quatro colunas com o `data-curto` no lugar do rótulo longo (o Recebido ocupa duas). `pedido-servicos` é o `details` dos serviços |
| Dica | `data-dica="<texto>"` em qualquer elemento abre um balão (`dica-balao`: fundo `--texto`, texto `--fundo`, `--raio-selo`, `--sombra-elevada`, 13px, no máximo 22rem com quebra; opacidade em 0,12s, sem espera) acima do elemento, ou embaixo se não couber, ao pairar e ao focar; sem `title` nativo (que não aparece em todo navegador e demora). O `dica.js` (`interface/js`, no `<head>` com `defer` da página que usa) cria um balão só e o posiciona com `position: fixed` pelo `getBoundingClientRect`, porque o `overflow` da `tabela-rolagem` cortaria um balão de pseudo-elemento; o balão é `aria-hidden` e nunca recebe o ponteiro, então **o texto também tem de estar no DOM** para o leitor de tela. Esc, rolagem e redimensionar o fecham; sem mouse, o toque no elemento alterna a dica e o toque fora fecha. Atributos opcionais: `data-dica-min-largura="N"` (só vale com a janela de N px ou mais), `data-dica-foco` (no filho que ganha `tabindex="0"` só nessa largura, para o teclado abrir a dica) e `data-dica-sem-toque`. **Nota em dica** (pedido de compra): a segunda linha de uma célula de **valor** vira dica: a `td` ganha `tem-dica` (`cursor: help`), `data-dica` com as notas separadas por "; " e `data-dica-min-largura="1025"`; o valor fica num `dica-valor` (sublinhado pontilhado, com `tabindex="0"` e `data-dica-foco`) e o parcial `_notas_valor.html` põe uma `cel-sub cel-nota` por nota, com `id` (o `dica-valor` as aponta por `aria-describedby`), escondida na tabela larga (só o leitor de tela) e visível até 1024px, onde a dica não vale; a nota que cita um código o leva em `.mono` (o `data-dica` leva texto puro). As notas saem prontas da view (`compras.views._notas_dos_valores`, listas de `Nota` por coluna: `id`, texto e código), e a mesma lista serve à `data-dica` e ao parcial. Fora do padrão, de propósito: as ressalvas do item (`cel-excecao`) e o "Controle por valor", que são avisos e ficam sempre visíveis. Uso: Pedido, Já entrou, Estoque e Recebido nos itens do pedido de compra, e o nome do material cortado (`itens.js`) |
| Copiar ao clicar | `copiavel` (um `button type="button"` com cara de texto: herda cor, tamanho e família, sem borda nem fundo; `.mono` o mantém em fonte mono e em negrito; `cursor: copy`, sublinhado pontilhado ao pairar e o anel de foco de sempre), com `data-copiar` (o texto), `data-copiar-o-que` ("Código", "Nome": o retorno é "Código copiado") e `aria-label="Copiar <o que> <texto>"`. O retorno é o `copiado-aviso` (chip escuro `position: fixed` junto do botão, `aria-hidden`, com o texto) e um `p.visually-hidden[role="status"]` com `data-copiado-voz` que anuncia a mesma frase; o `itens.js` (no `<head>`, `defer`) os atende. Usa `navigator.clipboard` só em contexto seguro e cai no `textarea` com `execCommand("copy")` (a produção é HTTP direto). Sem JavaScript o botão não faz nada e parece texto (`html:not(.js) .copiavel`). No toque, tocar no nome cortado abre a dica (o texto inteiro, acima) e também copia (o "Copiado" sai embaixo): um gesto só, sem controle a mais. Uso: o código e o nome do material nos itens do pedido de compra |
| Linha do tempo | `linha-tempo` (a `ol`, do mais recente para o mais antigo), `linha-tempo-evento` (o `li`: a data à esquerda, o fato à direita e um filete `--borda` entre eventos; até 640px a data vai acima), `linha-tempo-quando` (a data e a hora em `texto-suave`), `linha-tempo-corpo`, `linha-tempo-texto` e `linha-tempo-mais` (o `li` do "Ver eventos anteriores", trocado pelo bloco seguinte via HTMX); uso: o pedido de compra |
| Ações | `acoes`; `acao-recolhida` (ação em dois passos num `details`, sem JavaScript: o `summary` é um botão, em geral `botao botao-texto botao-perigo` com reticências, "Cancelar o recebimento…"; aberto, o que confirma fica embaixo, depois de um filete) |
| Layout público | `publico-topo` (preso ao rolar, ganha a superfície e a linha de baixo pela rolagem, sem JavaScript; a marca num quadrado tonal; com a conta aberta e até 480px, a marca e o Sair ficam só com o ícone), `publico-conta`, `publico-topo-interno`, `publico-conteudo`, `publico-cabecalho`, `publico-sub`, `publico-rodape`, `marca`, `link-discreto` |
| Casca do almoxarifado | `app` (fundo `--fundo`), `app-lateral`, `app-lateral-topo`, `app-lateral-painel`, `app-menu`, `app-menu-item` (pílula; o atual em `--secundario-superficie`, em negrito, com `aria-current="page"`), `app-menu-separador` (antes de Cadastros, só no menu estreito), `app-menu-botao`, `app-conta`, `app-coluna`, `app-principal`, `pagina-cabecalho` (o `rotulo-secao` dele é a migalha "Pedidos ›", sem maiúsculas; título de 26px); o bloco `cabecalho` do `base_almoxarifado.html` troca o `pagina-cabecalho` inteiro (o pedido de compra põe ali só o `link-voltar`, porque o `h1` vai no `pedido-topo`), `pagina-sub`, `pagina-acoes`, `link-voltar`. Barra do topo `app-topo` (72px, presa no alto): `app-topo-nome`, `app-topo-busca` (bloco `topo_busca`, no painel e em Compras), `app-topo-usuario` com `app-topo-dados` e `app-topo-avatar` (iniciais em branco sobre `--destaque-superficie-texto`, ou o ícone `usuario`). Acima de 1286px, o menu estreito de 88px, sem borda: a marca num quadrado tonal azul de 48px, ícone sobre rótulo, o atual com o ícone na pílula tonal de 56×32, a lista rolando com a marca e o Sair presos; `app-menu-contador` no canto da pílula (vermelho forte com o número em branco, `aria-hidden`, e o texto escondido ", 2 para atender"); no pé só o `app-conta-sair` (o ícone, com `aria-label`): `app-conta-avatar` e `app-conta-dados` ficam para o menu aberto até 1286px. Até 1286px, o cabeçalho com o botão de menu, e a barra do topo só com a busca |
| Impressão | `nao-imprimir`, `so-tela`, `folha-recibo` |

## Ganchos sem CSS

Classes que estão nos templates só para um script ou um teste as acharem, sem desenho próprio:
`aba-vazia` (o painel ainda não carregado da página Formulários, que o `hx-trigger` procura),
`campo-qtd` (a quantidade do resultado da busca, que o `pedidos.js` escuta), `recibo-pedido` (a
coluna "Pedido" do recibo, que os testes leem), `menu-acoes-botao` (o `summary` do ⋮, que os testes
leem) `material-substitui` (o "substitui …" do de/para na busca da saída avulsa) e `confirmar-nao-lancar`
(o "Não lançar…" das travas, uma `acao-recolhida`, que os testes leem).
`scripts/conferir_classes.py` (fora da suíte) lista as classes dos templates sem regra de CSS e fora
desta lista.

## Selos

O estado vai sempre na palavra do selo. O ícone é reforço e vem do **tom**, desenhado pelo CSS no
`::before` do `.selo` (máscara de um SVG do Lucide em `data:` URI, na cor do texto, com
`mask-image` e `-webkit-mask-image`): os templates não mudam.

| Tom | Ícone |
|---|---|
| `selo-ok` | check |
| `selo-aviso` | alerta em triângulo |
| `selo-erro` | alerta em círculo |
| `selo-info` | info |
| `selo-neutro` | nenhum |

O selo que já traz um `svg` no markup (o "N no pedido", o `aba-selo`) não ganha o segundo
(`.selo:has(svg)::before`). Na impressão, o ícone some (`layouts.css`). Ícone por estado
(relógio em "Aguardando", por exemplo) fica possível depois, selo a selo, pondo o `svg` no markup.

## Dropdowns

Todo `select.campo-entrada` e todo `input.campo-entrada[list]` ganha, pelo `interface/js/dropdown.js`,
um painel no mesmo estilo do painel de resultados da busca de materiais: cartão com borda e sombra
elevada, sem legenda (o rótulo do campo vai no `aria-label` da lista), linhas de 14px com divisória,
opção marcada em tonal (`--secundario-superficie`) com o ícone `check` (nunca só a cor). O painel
nunca tem caixa de busca: no `select`, digitar pula para a opção que começa com o que se digitou
(as letras se acumulam por 0,8 s).

A base é uma só: `.painel-flutuante` (casca, entrada e saída animadas, em `componentes.css`) e o
`dropdown.js` (abrir e fechar, teclado, ARIA, posição, fechar por fora). Os tipos só montam o
controle: seleção simples (`select`), campo com lista (`input[list]`, texto livre), select digitável
(`select[data-dropdown-digitavel]`: campo de texto que filtra a lista, mas só vale uma opção dela;
placa e centro de custo) e árvore (`select[data-dropdown-arvore]`). A busca de materiais
(`#resultados`, `.busca-painel`) usa a mesma casca e o mesmo abrir e fechar por
`window.Dropdown.abrirPainel` e `fecharPainel`. O elemento original continua na página, escondido,
e guarda o valor e dispara `change`: quem troca o valor de um `select` por script precisa disparar
`change`. Fora do escopo: o Django admin e `<input type="date">`.

## Ícones

`{% include "interface/_icone.html" with nome="busca" %}` desenha um SVG inline no estilo
Lucide (traço 1.5, `currentColor`, `aria-hidden`). O conjunto é fechado: `caixa`, `busca`,
`mais`, `menos`, `lixeira`, `impressora`, `sair`, `seta-direita`, `seta-esquerda`, `alerta`,
`check`, `menu`, `fechar`, `painel`, `recibo`, `catalogo`, `cadastros`, `saida`, `enviar`,
`olho`, `robo`, `grafico`, `trocar`, `atualizar`, `caixa-check`, `filtro`, `seta-baixo`, `lapis`,
`usuario`, `cadeado`, `relogio`, `info`, `check-duplo`, `escudo`, `chave-inglesa`, `kebab`,
`calendario`, `documento` e `caminhao`. Nome desconhecido não desenha nada. Ícone novo entra no
`_icone.html`, com os traços do Lucide. Os ícones dos selos não passam por ele (são máscaras no
CSS). Nunca emoji na interface.

## Movimento

- Transições de 0.15s em hover e foco; `scale(.98)` no clique dos botões.
- O cartão de opção sobe 2px no hover e a seta anda 4px.
- O cartão de sucesso do pedido entra com 0.4s (`subir`).
- `prefers-reduced-motion: reduce` zera transições e animações.
- Sem *scroll reveal* nem animação de entrada em listas.

## Regras que continuam

- Estado nunca só por cor: todo selo e aviso tem texto; o item atual do menu e a página atual da
  paginação também mudam de peso.
- Códigos em `.mono`.
- Foco visível: anel de 2px no destaque, afastado 2px (`:focus-visible`).
- Alvos de toque de 44px ou mais na área interna e de 48px nos formulários públicos (a altura do
  controle de cada ritmo), inclusive o botão de ícone; o desenho pode ser menor, a área de toque não.
- Tabelas sempre dentro de `.tabela-rolagem`: a página não rola de lado.
- Scripts no `<head>` com `defer`; logout por POST num formulário único; o `htmx-config`
  com `noSwap` fica no `base.html`.
- Bloco de cabeçalho vazio (`rotulo`, `sub`) não deixa buraco: o `<p>` do layout fica sem
  espaço dentro e some pelo `:empty`.
- Os resultados da busca de materiais abrem num painel preso ao campo e fecham com Esc ou ao sair
  da área; sem JavaScript ficam na página. Os formulários públicos buscam só pelo nome; a saída
  avulsa também pelo código.
- Sem espaço para a coluna ao lado dos passos, "Seu pedido" vira uma barra fixa no rodapé que abre
  uma gaveta (`<dialog>`); sem JavaScript, ou com espaço, o pedido aparece na página.
- Até 1286px de largura a barra lateral vira cabeçalho com o botão `menu`/`fechar`
  (`aria-expanded`, Esc fecha). Sem JavaScript, a navegação fica aberta.

## Impressão

`@media print` em `layouts.css` esconde a casca (barra lateral, cabeçalho da página,
mensagens, topo e rodapé públicos), `.nao-imprimir` e `.so-tela`, tira fundos e sombras e o ícone
dos selos. Em `pedidos.css`, cada `.folha-recibo` sai numa folha e **redefine os tokens que usa com
os valores de antes da troca do visual** (texto, bordas, raios e o cabeçalho da tabela em
maiúsculas): o recibo impresso sai idêntico ao do Clean, e os selos do recibo viram contorno cinza
com texto preto. Mudar o recibo no papel é decisão própria, nunca efeito de um token novo. O
`scripts/capturar_telas.py --recibo <n> --comparar-com <pasta>` compara a impressão pixel a pixel.

## Tela nova

1. Carregue a skill `design-tonal` e leia este arquivo.
2. Estenda `interface/base_publico.html` (blocos `rotulo`, `heading`, `sub`, `page`,
   `rodape`) ou `interface/base_almoxarifado.html` (`rotulo`, `heading`, `sub`, `tools`,
   `page`).
3. Monte a página só com o vocabulário acima e com as combinações de cor permitidas. CSS próprio da
   app fica no CSS da app, carregado pelo bloco `extra_css`, e só usa tokens.
4. Destino novo do menu entra em `ITENS_MENU` (`interface/navegacao.py`) com um ícone do
   conjunto (e a rota em `contas.acesso.REGRAS_POR_ROTA`).
5. Confira a 320, 375, 768, 1280 e 1440px, sem rolagem lateral: `scripts/capturar_telas.py`
   (fora da suíte, com o servidor de desenvolvimento no ar) gera as capturas e avisa a rolagem.
