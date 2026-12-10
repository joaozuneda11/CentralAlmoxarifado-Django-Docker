"""Escala de breakpoints (docs/DESIGN.md, "Breakpoints").

O CSS não aceita variável dentro de `@media` nem de `@container`, então a escala não pode ser um
token: este teste lê todos os CSS do projeto e recusa qualquer largura fora dela, para um valor
solto (600, 860, 1180…) não voltar. Roda sem banco.
"""

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]

# Viewport (`@media`): a escala é 480, 640, 1024 e 1286. O par "até N / a partir de N+1" evita que
# as duas faixas valham ao mesmo tempo na largura exata.
MEDIA = {480, 481, 640, 641, 1024, 1025, 1286, 1287}
# Componente (`@container`): a largura do bloco, não a da janela. 1040px é a da lista do painel
# (a tabela de 65rem): é onde a lista vira tabela, e ela não cabe em 1024px.
CONTAINER = {480, 481, 768, 960, 1040}

CONSULTA = re.compile(r"@(media|container)\b([^{]*)\{")
LARGURA = re.compile(r"(?:(?:min|max)-)?width\s*(?:[<>]=?|:)\s*([0-9.]+)\s*([a-z%]*)")


def arquivos_css():
    caminhos = sorted(RAIZ.glob("*/static/*/css/*.css"))
    assert caminhos, "nenhum CSS encontrado"
    return caminhos


def larguras(texto):
    """(tipo, valor, unidade, trecho) de cada largura de `@media`/`@container` do texto."""
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.DOTALL)
    for achado in CONSULTA.finditer(texto):
        tipo, condicao = achado.group(1), achado.group(2).strip()
        for largura in LARGURA.finditer(condicao):
            yield tipo, largura.group(1), largura.group(2), f"@{tipo} {condicao}"


def test_ha_consultas_de_largura_para_conferir():
    assert sum(1 for c in arquivos_css() for _ in larguras(c.read_text(encoding="utf-8"))) > 50


@pytest.mark.parametrize("caminho", arquivos_css(), ids=lambda c: c.name)
def test_toda_largura_esta_na_escala(caminho):
    fora = []
    for tipo, valor, unidade, trecho in larguras(caminho.read_text(encoding="utf-8")):
        escala = MEDIA if tipo == "media" else CONTAINER
        if unidade != "px" or float(valor) not in escala:
            fora.append(trecho)
    assert not fora, (
        f"{caminho.relative_to(RAIZ)}: largura fora da escala do docs/DESIGN.md "
        f"(viewport {sorted(MEDIA)}, container {sorted(CONTAINER)}): {fora}"
    )


def test_o_js_usa_as_mesmas_larguras():
    fila = (RAIZ / "pedidos/static/pedidos/js/fila-robo.js").read_text(encoding="utf-8")
    assert 'matchMedia("(max-width: 1286px)")' in fila
    pedidos = (RAIZ / "pedidos/static/pedidos/js/pedidos.js").read_text(encoding="utf-8")
    assert "var LARGURA_LADO_A_LADO = 960;" in pedidos


def test_o_design_md_documenta_a_escala():
    texto = (RAIZ / "docs/DESIGN.md").read_text(encoding="utf-8")
    assert "## Breakpoints" in texto
    for valor in (480, 640, 1024, 1286, 768, 960, 1040):
        assert f"{valor}px" in texto, f"{valor}px não está no docs/DESIGN.md"
