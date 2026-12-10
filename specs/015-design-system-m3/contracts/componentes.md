# Contrato: vocabulário de componentes

Regra geral (FR-007, research R1): a classe que existe continua com o mesmo nome e a mesma função;
muda só o desenho. Renomear exige motivo escrito no PR e o ajuste, no mesmo PR, dos scripts e dos
testes que a usam. O `docs/DESIGN.md` da entrega 1 é a versão normativa desta tabela.

## O que fica, com desenho novo (entrega 1)

| Componente | Classes (sem mudança de nome) | Desenho novo |
|---|---|---|
| Botões | `botao` + `botao-primario`, `botao-secundario` (`botao-destaque`, `botao-perigo`, `botao-ok`), `botao-texto`, `botao-icone`, `botao-bloco`, `botao-suave` | pílula (`--raio-pilula`); primário = cheio; secundário = contorno (`--contorno`); suave = tonal (`--secundario-superficie`); texto = sem fundo, hover em `--destaque-superficie`; ícone = área de toque de 44px na área interna e 48px na pública (`--altura-controle`), com o círculo do desenho de 40px dentro |
| Campos | `campo`, `campo-rotulo`, `campo-entrada`, `campo-dica`, `campo-erro`, `campo-com-erro`, `campo-busca`, … | caixa com `--contorno`; foco com borda de 2px em `--destaque`; erro com `--erro-forte` na borda, no rótulo e no texto com ícone. Na área interna o rótulo continua fixo acima |
| Selos | `selo` + `selo-ok`, `selo-aviso`, `selo-erro`, `selo-info`, `selo-neutro`; `aba-selo` | contêiner de status, `--raio-selo`, **ícone pelo tom no `::before`** (R12): `check`, triângulo de alerta, `alerta` e `info`; o neutro sem ícone; o selo com `svg` próprio não ganha outro; o `aba-selo` passa a mostrar o próprio `svg` em toda largura; na impressão, sem ícone |
| Avisos | `aviso` + variações | contêiner de status com raio de 16px e ícone |
| Cartões | `cartao`, `cartao-titulo`, `cartao-sutil`, `cartao-opcao` | `cartao`: fundo branco com `--borda` e raio de 16px; `cartao-sutil`: `--superficie-media` sem borda; `cartao-opcao`: ícone num quadrado de 48px em `--destaque-superficie` |
| Tabela | `tabela-rolagem`, `tabela`, … | cabeçalho em `--texto-secundario` 500; divisórias em `--borda`; hover em `--superficie` |
| Abas | `abas`, `aba`, `aba-ativa`, … | a pasta continua; a aba ativa ganha a cor tonal |
| Diálogo, painel flutuante, dropdown | `dialogo-confirmacao*`, `painel-flutuante`, `dropdown*` | raio de 16px (o diálogo, 28px), `--sombra-elevada`, opção marcada em tonal com `check` |
| Paginação, filtros recolhíveis, passos, materiais, carrinho, folha, recibo | os de hoje | tokens novos; a composição muda nas entregas 3 e 4 |
| Casca | `app`, `app-lateral`, `app-menu`, `app-menu-item`, `app-menu-botao`, `app-conta`, … | menu estreito acima de 1286px (R6); entrega 2 |

## O que entra

Os chips de rádio e os chips com lista que o painel teve na entrega 2 foram trocados pelo controle
segmentado e pelo botão "Filtros" (ver `contracts/painel.md` e o `docs/DESIGN.md`).

| Componente | Classes | Onde | Markup (resumo) |
|---|---|---|---|
| Indicadores | `indicadores` (grade), `indicador`, `indicador-critico`, `indicador-rotulo`, `indicador-numero`, `indicador-nota`, `indicador-nota-alerta`, `indicador-acao` | painel (2) | `<section class="indicadores" aria-label="Resumo">` com um `div.indicador` por cartão; o link do filtro cobre o cartão (`indicador-link`, `aria-current="true"` quando o filtro está ativo), e as ações ficam acima dele (`position: relative`) |
| Controle segmentado | `segmentos` (o `fieldset`), `segmentos-lista`, `segmento` (o `label`), `segmento-entrada` (o rádio, escondido do desenho e focável), `segmento-texto` | painel (2) | `<fieldset class="segmentos"><legend class="visually-hidden">Situação</legend><div class="segmentos-lista"><label class="segmento"><input type="radio" class="segmento-entrada" name="situacao" value="parcial"><span class="segmento-texto">check + Parcial</span></label>…</div></fieldset>`; o `check` só aparece no segmento marcado |
| Botão "Filtros" | `filtros-menu`, `filtros-botao`, `filtros-botao-ativo`, `filtros-contagem`, `filtros-menu-painel`, `filtros-menu-grade`, `filtros-menu-acoes` | painel (2) | `<details class="filtros-menu" data-menu><summary class="botao botao-secundario filtros-botao" aria-label="Filtros (2 ativos)">filtro + Filtros <span class="filtros-contagem" data-filtros-contagem>2</span></summary><div class="filtros-menu-painel painel-flutuante">…campos…</div></details>` |
| Menu de ações | `menu-acoes`, `menu-acoes-acima` (nas duas últimas linhas), `menu-acoes-lista` | lista do painel (2) | `<details class="menu-acoes" data-menu><summary class="botao botao-icone" aria-label="Ações do pedido P-000123">kebab</summary><ul class="menu-acoes-lista">…links…</ul></details>` |
| Botão flutuante | `fab` | painel (2) | `<a class="fab nao-imprimir" href="{% url 'pedidos:avulsa' %}">mais + "Saída avulsa"</a>`; no celular sobe acima da área segura; a página ganha recheio embaixo para nada ficar coberto |
| Contador do menu | `app-menu-contador` | casca (2) | `<span class="app-menu-contador"><span aria-hidden="true">2</span><span class="visually-hidden">, 2 para atender</span></span>` depois do ícone, dentro do `app-menu-item` |
| Conta compacta | `app-conta-avatar` | casca (2) | iniciais num círculo, com o nome e a matrícula em `title` e em texto para o leitor de tela; "Sair" com `aria-label` |
| Campo flutuante | `campo-flutuante` (modificador do `campo`) | formulários públicos (3) | ver `campos-publicos.md` |

## Script novo: `interface/js/menus.js`

- Atua em todo `details[data-menu]`: abrir um fecha os outros; Esc fecha o aberto e devolve o foco ao
  `summary`; clique fora fecha.
- Carregado no `<head>` com `defer`, como os outros (regra do HTMX).
- Sem ele, o `<details>` continua abrindo e fechando nativamente.

## Ícones novos (`_icone.html`)

`kebab` (ellipsis-vertical), `calendario`, `documento` (file-text) e `caminhao` (truck, para o item
Compras do menu), com os traços do Lucide e `stroke-width` 1.5, como os demais. Os ícones dos selos
não passam pelo `_icone.html`: são máscaras no CSS (R12).

## Telas-chave (capturas, R14)

O script de capturas percorre esta lista a 320, 375, 768, 1280 e 1440px:

- públicas: início, formulário de limpeza (vazio, com 2 materiais e com a gaveta aberta no celular),
  formulário das viaturas com a folha aberta, sucesso, consulta pública, login (equipe e solicitante,
  a mesma tela, também com o preenchimento automático), troca de senha, bloqueio por tentativas
  (`contas/bloqueado.html`), Meus pedidos e um pedido meu (`meu_pedido.html`), acesso negado público;
- internas: painel (sem filtro, com filtro, com o ⋮ aberto numa linha do meio e na última), detalhe aguardando atendimento,
  detalhe atendido, edição, saída avulsa, Automações (Visão geral, Lançamento no SCPI, Entradas no
  SCPI e Pedidos de compra), Compras (lista de pedidos, pedido, receber e recebimento), Curva ABC,
  Formulários, Autorizações (Segurança do Trabalho), acesso negado;
- o menu estreito a 1366×650 (a altura útil da janela num monitor de 1366×768);
- impressão: o recibo em PDF (SC-007), com e sem material acrescentado pelo almoxarifado.
