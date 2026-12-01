"""As páginas públicas rodam no Chrome 79 dos tablets (VERSAO_CHROME_TABLET_SAEP no .env.example).

Um script com sintaxe nova demais (`?.`, `??`, métodos privados de classe: Chrome 80 a 84) falha
inteiro na leitura, sem aviso na tela: foi o que deixou o htmx 4 sem funcionar nos tablets. Estes
testes barram a volta disso nos scripts que as páginas públicas carregam. A conferência é textual
(sem um leitor de JavaScript no projeto), com os comentários tirados antes.
"""

import re
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders

# Os scripts do projeto que o base.html e o formulário público carregam.
SCRIPTS_PUBLICOS = [
    "interface/js/compat.js",
    "interface/js/shell.js",
    "interface/js/dropdown.js",
    "interface/js/filtros.js",
    "interface/js/menus.js",
    "interface/js/abas.js",
    "interface/js/rolagem.js",
    "interface/js/dialogo.js",
    "pedidos/js/pedidos.js",
]
HTMX_COMPAT = "interface/vendor/htmx/htmx-4.0.0.chrome79.min.js"

# Sintaxe posterior ao Chrome 79.
SINTAXE_NOVA = {
    "encadeamento opcional `?.` (Chrome 80)": re.compile(r"\?\.(?!\d)"),
    "`??` e `??=` (Chrome 80/85)": re.compile(r"\?\?"),
    "`||=` e `&&=` (Chrome 85)": re.compile(r"\|\|=|&&="),
    "membro privado de classe `#nome` (métodos: Chrome 84)": re.compile(
        r"(?<![\w&\"'#])#[A-Za-z_]\w*\s*\("
    ),
}
# APIs que o Chrome 79 não tem (o compat.js define as que o htmx usa; os scripts do projeto não as
# usam). Seletores que lançam erro no 79 em querySelector/matches/closest também entram.
APIS_NOVAS = {
    ".replaceChildren(": "Chrome 86",
    ".replaceAll(": "Chrome 85",
    ".at(": "Chrome 92",
    "structuredClone(": "Chrome 98",
    "Object.hasOwn(": "Chrome 93",
    ".findLast(": "Chrome 97",
    ".findLastIndex(": "Chrome 97",
    "Promise.any(": "Chrome 85",
    "Promise.withResolvers(": "Chrome 119",
    "AbortSignal.timeout(": "Chrome 103",
    "AbortSignal.any(": "Chrome 116",
    "crypto.randomUUID(": "Chrome 92",
    ".showPicker(": "Chrome 99",
    ".checkVisibility(": "Chrome 105",
    ".toSorted(": "Chrome 110",
    "Object.groupBy(": "Chrome 117",
    ":has(": "Chrome 105",
    ":is(": "Chrome 88",
    ":where(": "Chrome 88",
    ":focus-visible": "Chrome 86",
}


def _sem_comentarios(js):
    js = re.sub(r"/\*.*?\*/", "", js, flags=re.S)
    return re.sub(r"(^|[^:\\])//.*$", r"\1", js, flags=re.M)


def _ler(caminho):
    arquivo = finders.find(caminho)
    assert arquivo, caminho
    return Path(arquivo).read_text(encoding="utf-8")


@pytest.mark.parametrize("caminho", SCRIPTS_PUBLICOS)
def test_scripts_publicos_sem_sintaxe_nova(caminho):
    js = _sem_comentarios(_ler(caminho))
    achados = [nome for nome, padrao in SINTAXE_NOVA.items() if padrao.search(js)]
    assert not achados, f"{caminho} usa {achados}: o Chrome 79 dos tablets não lê o arquivo"


@pytest.mark.parametrize("caminho", [c for c in SCRIPTS_PUBLICOS if c != "interface/js/compat.js"])
def test_scripts_publicos_sem_api_nova(caminho):
    js = _sem_comentarios(_ler(caminho))
    achados = [f"{api} ({versao})" for api, versao in APIS_NOVAS.items() if api in js]
    assert not achados, f"{caminho} usa {achados}, que o Chrome 79 dos tablets não tem"


def test_htmx_servido_e_o_transpilado_para_o_chrome_79():
    js = _ler(HTMX_COMPAT)
    assert js.startswith("/* htmx 4.0.0"), "gere com scripts/htmx_chrome79.sh"
    achados = [nome for nome, padrao in SINTAXE_NOVA.items() if padrao.search(js)]
    assert not achados, f"o htmx servido tem {achados}: gere de novo com scripts/htmx_chrome79.sh"
    # O :not() com seletor composto lança erro no Chrome 79 a cada troca de conteúdo.
    assert "title:not(svg title)" not in js
    # Os ajudantes da transpilação ficam dentro da função; só o htmx vai para a janela.
    assert js.rstrip().endswith("window.htmx=htmx;})();")


# As folhas que as páginas públicas carregam. `inset` e as abreviações lógicas (Chrome 87) são
# ignoradas no 79: foi o `inset` que deixou o botão da linha do material com 0×0 px. No pedidos.css,
# só as regras das telas internas (recibo, entrega, tabelas do painel) ainda podem usá-las.
CSS_PUBLICOS = [
    "interface/css/fundacao.css",
    "interface/css/componentes.css",
    "interface/css/layouts.css",
    "pedidos/css/pedidos.css",
    "contas/css/entrar.css",
]
PROPRIEDADES_NOVAS = re.compile(
    r"(?:^|[\s;{])((?:inset|margin|padding|border)(?:-inline|-block)?)\s*:", re.M
)
SELETORES_INTERNOS = ("recibo", "entrega", "tabela-pedidos", "tabela-painel")


def _regras(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return re.findall(r"([^{}]+)\{([^{}]*)\}", css)


@pytest.mark.parametrize("caminho", CSS_PUBLICOS)
def test_css_publico_sem_inset_nem_abreviacao_logica(caminho):
    achados = []
    for seletor, corpo in _regras(_ler(caminho)):
        novas = set(PROPRIEDADES_NOVAS.findall(corpo)) - {"margin", "padding", "border"}
        if not novas:
            continue
        if caminho == "pedidos/css/pedidos.css" and any(s in seletor for s in SELETORES_INTERNOS):
            continue
        achados.append(f"{seletor.strip()} → {sorted(novas)}")
    assert not achados, f"{caminho}: use as propriedades físicas (Chrome 79 dos tablets): {achados}"


def test_linha_do_material_e_do_pedido_nao_dependem_de_has():
    # O Chrome 79 descarta a regra inteira com `:has()`: a linha da busca e a do pedido usam as
    # classes que o _resultados.html e o pedidos.js põem (`material-dois-passos`, `linha-aberta`).
    css = _ler("pedidos/css/pedidos.css")
    assert ":has([data-adicionar]" not in css
    assert ":has([data-alterar]" not in css
    # O <button> absoluto não se estica entre left e right no Chrome 79: precisa da largura.
    regras = {s.strip(): c for s, c in _regras(css)}
    assert "width:" in regras[".js .material-abrir"]
    assert "width:" in regras[".js .carrinho-linha > .material-abrir"]


def test_compat_so_define_o_que_falta():
    js = _ler("interface/js/compat.js")
    assert "if (!Tipo.prototype.replaceChildren)" in js
    assert "if (!String.prototype.replaceAll)" in js
