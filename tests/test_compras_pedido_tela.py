"""O detalhe do pedido de compra redesenhado (spec 016, `contracts/pedido.md`, redesenho de
2026-12-14): o topo e o balanço, a resposta do estado, o destravamento dentro da página, os itens
em dois grupos, os recebimentos em andamento e o que veio de fora do Central.

Escritos antes da implementação. As afirmações são por texto e pelas marcas que o contrato
nomeia (rótulos, números, `pedido-topo`, `aviso-*`, `scope="colgroup"`, `data-rotulo`), nunca
por CSS. A página é lida como texto corrido (`_plano`); a tabela dos itens, pela linha do
material (`_linha_do_material`), com as nove colunas do contrato. Nos indicadores do balanço vale
a ordem "rótulo, depois valor" da tabela do contrato.
"""

import html
import re
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Importacao, Material, ParDePara
from compras import consultas, servicos
from compras import situacao as situacao_pedido
from compras.models import (
    EntradaForaDoCentral,
    ItemPedidoCompra,
    PedidoCompra,
    Recebimento,
    TransicaoPedido,
    TravaPedido,
)
from contas.acesso import GRUPO_ATENDIMENTO
from pedidos.models import ExecucaoRobo
from tests.compras_cenario import (
    ANO,
    entrada_fora,
    importar_pedido,
    lancar,
    pedido_padrao,
    preparar,
    recebimento_antigo,
    tirar_da_importacao,
    usuario_recebedor,
)
from tests.papeis import usuario_com

pytestmark = pytest.mark.django_db

A, B, C = "006.011.020", "023.003.004", "031.001.001"
SERVICO_1, SERVICO_2 = "800.004.002", "800.009.185"
ENTRADAS = reverse("automacoes:pagina") + "?aba=entradas"
SCPI = ("Pedido", "Já entrou", "Saldo a entregar")
BALANCO = (*SCPI, "Recebido", "Reservado", "Livre para receber")
COLUNAS = [
    "Item",
    "Material",
    "Pedido",
    "Já entrou",
    "Saldo",
    "Estoque",
    "Recebido",
    "Reservado",
    "Saldo livre",
]
MENSAGEM_CONFERENCIA = (
    "Precisa de conferência: o SCPI reduziu o saldo de algum item depois de o recebimento ser "
    "preparado. Confira os recebimentos abaixo antes de lançar."
)
RECUSA_TRAVADO = "Este pedido não aceita recebimento: o pedido está travado."
RECUSA_AUSENTE = "Este pedido não aceita recebimento: o pedido não veio na última importação."
RECUSA_EXERCICIO = "Este pedido não aceita recebimento: o pedido é de outro exercício."
SO_SERVICOS = "Só serviços: não há material para receber pelo Central."
BLOCOS = ("aviso-erro", "aviso-ok", "aviso-atencao", "aviso-info")
CARTAO_SCPI = "O que o SCPI tem e o Central não"
RESERVA = "Reserva o saldo até uma importação de pedidos a refletir."


@pytest.fixture
def logado(client):
    """Atendimento e Gestão: tem `receber_compras` e `operar_automacoes`."""
    usuario = usuario_recebedor()
    client.force_login(usuario)
    return usuario


@pytest.fixture
def pedido():
    return pedido_padrao()


# --- Leitura da página --------------------------------------------------------------------------


def _url(pedido):
    return reverse("compras:pedido", args=[pedido.pk])


def _abrir(client, pedido) -> str:
    resposta = client.get(_url(pedido))
    assert resposta.status_code == 200
    return resposta.text


def _plano(texto: str) -> str:
    """O texto corrido da página: sem marcas, com os espaços colapsados e sem espaço antes da
    pontuação (a marca que fecha antes de um ponto não o separa do que veio antes)."""
    sem_codigo = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", texto, flags=re.S)
    sem_marcas = re.sub(r"<[^>]+>", " ", sem_codigo)
    corrido = re.sub(r"\s+", " ", html.unescape(sem_marcas)).strip()
    return re.sub(r" ([.,;:])", r"\1", corrido)


def _local(momento, formato: str) -> str:
    return timezone.localtime(momento).strftime(formato)


def _titulo(texto: str, titulo: str):
    achado = re.search(rf"<h[1-6][^>]*>(?:(?!</h[1-6]>).)*?\b{re.escape(titulo)}\b", texto, re.S)
    assert achado, f"a página não tem a seção {titulo!r}"
    return achado


def _secao(texto: str, titulo: str) -> str:
    """Do título da seção até o próximo título (o contrato nomeia as seções)."""
    achado = _titulo(texto, titulo)
    proximo = re.search(r"<h[1-6]\b", texto[achado.end() :])
    fim = achado.end() + proximo.start() if proximo else len(texto)
    return texto[achado.start() : fim]


def _celulas(trecho: str) -> list[list[str]]:
    """As linhas da tabela do trecho, cada uma com o HTML das suas células."""
    return [
        re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", linha, re.S)
        for linha in re.findall(r"<tr\b[^>]*>(.*?)</tr>", trecho, re.S)
    ]


def _linha_do_material(texto: str, codigo: str) -> list[str]:
    """As nove células (HTML) da linha do material na tabela dos itens."""
    linhas = [c for c in _celulas(_secao(texto, "Itens")) if codigo in " ".join(c)]
    assert len(linhas) == 1, f"{codigo}: {len(linhas)} linhas"
    assert len(linhas[0]) == len(COLUNAS), [_plano(c) for c in linhas[0]]
    return linhas[0]


def _balanco(texto: str, rotulos=BALANCO, marca: str = "No SCPI · posição de") -> dict[str, str]:
    """O texto de cada indicador do balanço (do rótulo ao rótulo seguinte), na ordem do contrato.
    O último leva só os caracteres que o seguem (as notas)."""
    plano = _plano(texto)
    inicio = plano.find(marca)
    assert inicio >= 0, f"a página não tem o grupo {marca!r}"
    achados, posicao = [], inicio
    for rotulo in rotulos:
        posicao = plano.find(rotulo, posicao)
        assert posicao >= 0, f"o balanço não tem o indicador {rotulo!r}"
        achados.append((rotulo, posicao))
        posicao += len(rotulo)
    textos = {}
    for n, (rotulo, comeco) in enumerate(achados):
        fim_do_rotulo = comeco + len(rotulo)
        limite = achados[n + 1][1] if n + 1 < len(achados) else fim_do_rotulo + 90
        textos[rotulo] = plano[fim_do_rotulo:limite].strip()
    return textos


def _comeca_com(texto: str, valor: str) -> bool:
    """O texto abre com o valor inteiro ('10' não casa com '100')."""
    return re.match(rf"{re.escape(valor)}(?!\d)", texto) is not None


# --- Cenários -----------------------------------------------------------------------------------


def _um_material():
    """Um material: 100 pedidos, 30 já entraram, saldo 70 no SCPI."""
    return importar_pedido(
        [{"item": 1, "codigo": A, "quantidade": "100", "ja_entrou": "30"}],
        data=timezone.localdate() - timedelta(days=5),
    )


def _so_servicos(numped=None):
    return importar_pedido(
        [
            {"item": 1, "codigo": SERVICO_1, "quantidade": "1", "ja_entrou": "1"},
            {"item": 2, "codigo": SERVICO_2, "quantidade": "1", "controle": "T"},
        ],
        **({"numped": numped} if numped else {}),
    )


def _misto():
    """Três materiais e dois serviços (o código `800.`, qualquer que seja o controle)."""
    return importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100", "ja_entrou": "30"},
            {"item": 2, "codigo": B, "quantidade": "20"},
            {"item": 3, "codigo": C, "quantidade": "10", "ja_entrou": "5"},
            {"item": 4, "codigo": SERVICO_1, "quantidade": "1", "ja_entrou": "1"},
            {"item": 5, "codigo": SERVICO_2, "quantidade": "1", "controle": "T"},
        ]
    )


def _concluido(usuario):
    """Um item de 10, recebido inteiro pelo Central e fora da importação (conclusão deduzida)."""
    pedido = importar_pedido(
        [{"item": 1, "codigo": C, "quantidade": "10"}], numped=f"00600/{ANO % 100:02d}"
    )
    recebimento = lancar(preparar(pedido, usuario, {1: "10"}, nf="9001"))
    return tirar_da_importacao(pedido), recebimento


# --- Topo ---------------------------------------------------------------------------------------


def test_o_topo_tem_o_unico_h1_com_a_identidade_e_sem_o_cabecalho_padrao(client, logado, pedido):
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    assert texto.count("<h1") == 1
    assert "pedido-topo" in texto and "pagina-cabecalho" not in texto
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", texto, re.S).group(1)
    assert "Pedido de compra" in _plano(h1)
    assert re.search(rf'class="[^"]*\bmono\b[^"]*"[^>]*>\s*{re.escape(pedido.rotulo)}\s*<', h1)
    # "Voltar aos pedidos" continua, sozinho no lugar do cabeçalho.
    assert 'class="link-voltar"' in texto and "Voltar aos pedidos" in plano
    assert f'href="{reverse("compras:pedidos")}"' in texto
    # O fornecedor, com o código em mono, e o canto direito.
    assert re.search(r'class="[^"]*\bmono\b[^"]*"[^>]*>\s*19502\s*<', texto)
    assert "FORNECEDOR SINTÉTICO LTDA" in plano
    assert f"Pedido de {pedido.data:%d/%m/%Y}" in plano and "Exercício" not in plano
    assert "Ausente do relatório desde" not in plano
    # O selo da situação e os botões de receber no topo; "Disponível" não repete o que os botões
    # já dizem.
    assert ">Com saldo</span>" in texto and ">Disponível</span>" not in texto
    assert "Receber total" in plano and "Receber parcial" in plano


def test_o_balanco_com_um_material_mostra_quantidade_com_unidade_e_as_notas(client, logado):
    ontem = timezone.localdate() - timedelta(days=1)
    pedido = _um_material()
    lancado = lancar(preparar(pedido, logado, {1: "10"}, nf="701", data=ontem))
    aberto = preparar(pedido, logado, {1: "5"}, nf="702")
    texto = _abrir(client, pedido)
    posicao = consultas.ultima_importacao_pedidos(pedido.exercicio).inicio
    assert f"No SCPI · posição de {_local(posicao, '%d/%m %H:%M')}" in _plano(texto)
    saldos = _balanco(texto)
    # No SCPI: 100 pedidos (com a unidade), 30 já entraram, 70 a entregar.
    assert _comeca_com(saldos["Pedido"], "100") and "UN" in saldos["Pedido"]
    assert _comeca_com(saldos["Já entrou"], "30")
    assert _comeca_com(saldos["Saldo a entregar"], "70")
    assert "No Central" in saldos["Saldo a entregar"]
    # No Central: 10 recebidos, 15 reservados (o lançado e o aberto) e 55 livres.
    assert _comeca_com(saldos["Recebido"], "10")
    assert f"última entrega {ontem:%d/%m}" in saldos["Recebido"]
    assert _comeca_com(saldos["Reservado"], "15")
    assert aberto.rotulo in saldos["Reservado"] and "Preparado" in saldos["Reservado"]
    assert lancado.rotulo not in saldos["Reservado"]  # só o aberto dá nome à nota
    assert _comeca_com(saldos["Livre para receber"], "55")
    assert "não aceita recebimento agora" not in saldos["Livre para receber"]


def test_o_balanco_com_varios_materiais_conta_so_materiais_e_poe_servicos_na_nota(client, logado):
    pedido = _misto()
    lancar(preparar(pedido, logado, {2: "5"}, nf="601"))
    aberto = preparar(pedido, logado, {1: "3"}, nf="602")
    saldos = _balanco(_abrir(client, pedido))
    # Os serviços (o 4 com "já entrou", o 5 com saldo) ficam fora de todas as contagens.
    assert saldos["Pedido"].startswith("3 itens") and "e 2 serviços" in saldos["Pedido"]
    assert saldos["Já entrou"].startswith("2 de 3 itens")  # os itens 1 e 3
    assert saldos["Saldo a entregar"].startswith("3 de 3 itens")
    assert saldos["Recebido"].startswith("1 de 3 itens")  # o item 2
    assert "última entrega" in saldos["Recebido"]
    assert saldos["Reservado"].startswith("2 de 3 itens")  # o item 2 (lançado) e o 1 (aberto)
    assert aberto.rotulo in saldos["Reservado"] and "Preparado" in saldos["Reservado"]
    assert saldos["Livre para receber"].startswith("3 de 3 itens")


def test_o_balanco_so_com_servicos_conta_servicos_e_nao_tem_o_grupo_central(client, logado):
    texto = _abrir(client, _so_servicos())
    saldos = _balanco(texto, SCPI)
    assert saldos["Pedido"].startswith("2 serviços")
    assert saldos["Já entrou"].startswith("1 de 2 serviços")
    assert saldos["Saldo a entregar"].startswith("1 de 2 serviços")
    assert "Livre para receber" not in _plano(texto)


def test_a_posicao_do_scpi_sem_importacao_do_exercicio_e_um_traco(client, logado, pedido):
    PedidoCompra.objects.filter(pk=pedido.pk).update(exercicio=ANO - 1)
    Importacao.objects.filter(tipo=Importacao.Tipo.PEDIDOS_COMPRA).update(exercicio=ANO)
    assert consultas.ultima_importacao_pedidos(ANO - 1) is None
    assert re.search(r"No SCPI · posição de\s*—", _plano(_abrir(client, pedido)))


def test_o_reservado_diz_quantos_recebimentos_estao_abertos(client, logado):
    pedido = _um_material()
    preparar(pedido, logado, {1: "1"}, nf="711")
    com_erro = preparar(pedido, logado, {1: "1"}, nf="712")
    Recebimento.objects.filter(pk=com_erro.pk).update(status="ERRO")
    reservado = _balanco(_abrir(client, pedido))["Reservado"]
    assert _comeca_com(reservado, "2") and "2 recebimentos abertos" in reservado


def test_o_livre_para_receber_avisa_quando_o_pedido_nao_aceita_recebimento(client, logado):
    pedido = _um_material()
    livre = _balanco(_abrir(client, pedido))["Livre para receber"]
    assert "não aceita recebimento agora" not in livre
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    livre = _balanco(_abrir(client, pedido))["Livre para receber"]
    assert _comeca_com(livre, "70") and "não aceita recebimento agora" in livre


# --- Resposta do estado -------------------------------------------------------------------------


def test_travado_responde_com_a_recusa_como_titulo_e_as_travas_abertas(client, logado, pedido):
    trava = servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    quando = _local(trava.criada_em, "%d/%m/%Y %H:%M")
    assert "aviso-erro" in texto and not any(b in texto for b in BLOCOS if b != "aviso-erro")
    assert plano.count("Este pedido não aceita recebimento:") == 1
    assert RECUSA_TRAVADO in plano
    assert f"A tela do SCPI mudou desde {quando}. O SCPI mudou: item 1." in plano
    assert plano.index(RECUSA_TRAVADO) < plano.index("A tela do SCPI mudou desde")
    assert "Receber total" not in plano and "Receber parcial" not in plano


@pytest.mark.parametrize(
    ("cenario", "recusa"), [("ausente", RECUSA_AUSENTE), ("outro_exercicio", RECUSA_EXERCICIO)]
)
def test_outra_recusa_e_um_aviso_de_atencao_com_a_recusa_como_titulo(
    client, logado, pedido, cenario, recusa
):
    if cenario == "ausente":
        tirar_da_importacao(pedido)
    else:
        PedidoCompra.objects.filter(pk=pedido.pk).update(exercicio=ANO - 1)
        pedido.refresh_from_db()
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    assert "aviso-atencao" in texto
    assert not any(b in texto for b in BLOCOS if b != "aviso-atencao")
    assert plano.count("Este pedido não aceita recebimento:") == 1 and recusa in plano
    assert "Tudo o que foi pedido entrou." not in plano
    assert "Receber total" not in plano
    if cenario == "ausente":
        desde = _local(pedido.ausente_desde.inicio, "%d/%m/%Y")
        assert f"Ausente do relatório desde {desde}" in plano


def test_concluido_responde_com_a_conclusao_a_ultima_entrega_e_a_recusa(client, logado):
    pedido, recebimento = _concluido(logado)
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    desde = _local(pedido.ausente_desde.inicio, "%d/%m/%Y")
    assert "Conclusão deduzida" in plano
    assert "aviso-ok" in texto and not any(b in texto for b in BLOCOS if b != "aviso-ok")
    assert "Conclusão deduzida pelos recebimentos do Central." in plano
    assert "Tudo o que foi pedido entrou" not in plano
    assert f"Última entrega em {recebimento.data_recebimento:%d/%m/%Y}." in plano
    # A recusa vem dentro do mesmo bloco, uma vez só.
    assert plano.count("Este pedido não aceita recebimento:") == 1 and RECUSA_AUSENTE in plano
    assert f"Ausente do relatório desde {desde}" in plano
    assert "Receber total" not in plano


def test_pedido_disponivel_nao_tem_bloco_de_resposta_so_os_botoes(client, logado, pedido):
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    assert not any(b in texto for b in BLOCOS)
    for frase in ("Este pedido não aceita recebimento", "Tudo o que foi pedido entrou"):
        assert frase not in plano
    assert "Só serviços" not in plano
    assert "Receber total" in plano and "Receber parcial" in plano


def test_so_servicos_responde_com_o_aviso_informativo_e_sem_botoes(client, logado):
    texto = _abrir(client, _so_servicos())
    plano = _plano(texto)
    assert "aviso-info" in texto and SO_SERVICOS in plano
    assert not any(b in texto for b in BLOCOS if b != "aviso-info")
    assert "Este pedido não aceita recebimento" not in plano
    assert "Receber total" not in plano and "Receber parcial" not in plano


def test_precisa_de_conferencia_e_um_aviso_a_parte_e_uma_nota_do_material(client, logado, pedido):
    preparar(pedido, logado, {1: "50"}, nf="721")
    ItemPedidoCompra.objects.filter(pedido=pedido, item=1).update(
        anulado=Decimal("30"), saldo_scpi=Decimal("20")
    )
    texto = _abrir(client, pedido)
    assert MENSAGEM_CONFERENCIA in _plano(texto)
    assert "Precisa de conferência" in _plano(_linha_do_material(texto, A)[1])
    assert "Precisa de conferência" not in _plano(_linha_do_material(texto, B)[1])


# --- Destravar no detalhe -----------------------------------------------------------------------


def _importacao_de_pedidos(pedido) -> Importacao:
    return Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        exercicio=pedido.exercicio,
    )


def _trava_destravavel(pedido) -> TravaPedido:
    """Um pedido travado com uma importação de pedidos posterior à trava: o serviço aceita o
    destravamento (`destravar_pedido` exige essa importação)."""
    trava = servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    TravaPedido.objects.filter(pk=trava.pk).update(criada_em=timezone.now() - timedelta(hours=2))
    _importacao_de_pedidos(pedido)
    return trava


def _destravar(client, pedido, **dados):
    return client.post(reverse("automacoes:destravar_pedido", args=[pedido.pk]), dados)


def _abertas(pedido) -> int:
    return TravaPedido.objects.filter(pedido=pedido, destravada_em__isnull=True).count()


def _formulario_de_destravar(texto: str, pedido):
    url = reverse("automacoes:destravar_pedido", args=[pedido.pk])
    return re.search(rf'(<form\b[^>]*action="{re.escape(url)}"[^>]*>)(.*?)</form>', texto, re.S)


def test_a_gestao_ve_o_destravamento_recolhido_no_bloco_do_travado(client, logado, pedido):
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    texto = _abrir(client, pedido)
    achado = _formulario_de_destravar(texto, pedido)
    assert achado, "o detalhe não tem o formulário que posta em automacoes:destravar_pedido"
    abertura, corpo = achado.groups()
    assert re.search(r'method="post"', abertura, re.I) and "csrfmiddlewaretoken" in corpo
    motivo = re.search(r'<(?:input|textarea)\b[^>]*\bname="motivo"[^>]*>', corpo)
    assert motivo and re.search(r"\brequired\b", motivo.group(0))
    assert 'maxlength="300"' in motivo.group(0)
    origem = re.search(r'<input\b[^>]*\bname="origem"[^>]*>', corpo)
    assert origem and 'type="hidden"' in origem.group(0) and 'value="pedido"' in origem.group(0)
    assert "Motivo do destravamento" in _plano(corpo)
    # Dentro de um `details` fechado, com o "Destravar…" no resumo.
    url = reverse("automacoes:destravar_pedido", args=[pedido.pk])
    recolhido = re.search(
        rf'<details\b([^>]*)>((?:(?!</details>).)*?)<form\b[^>]*action="{re.escape(url)}"',
        texto,
        re.S,
    )
    assert recolhido and "open" not in recolhido.group(1)
    assert "Destravar" in _plano(recolhido.group(2))
    assert "Quem destrava é a Gestão." not in _plano(texto)


def test_o_atendimento_le_que_quem_destrava_e_a_gestao_e_nao_recebe_o_formulario(client, pedido):
    client.force_login(usuario_com(GRUPO_ATENDIMENTO, username="40021"))
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    texto = _abrir(client, pedido)
    assert "Quem destrava é a Gestão." in _plano(texto)
    assert reverse("automacoes:destravar_pedido", args=[pedido.pk]) not in texto
    assert 'name="motivo"' not in texto and 'name="origem"' not in texto
    # O bloco do travado continua inteiro para quem só lê.
    assert RECUSA_TRAVADO in _plano(texto) and "A tela do SCPI mudou desde" in _plano(texto)


@pytest.mark.parametrize(
    ("permissoes", "ve_o_formulario"),
    [(("receber_compras",), False), (("receber_compras", "operar_automacoes"), True)],
)
def test_o_formulario_depende_da_permissao_operar_automacoes_e_nao_do_grupo(
    client, pedido, permissoes, ve_o_formulario
):
    usuario = usuario_com(username="40022")
    usuario.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="contas", codename__in=permissoes)
    )
    client.force_login(usuario)
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    texto = _abrir(client, pedido)
    assert (_formulario_de_destravar(texto, pedido) is not None) is ve_o_formulario
    assert ("Quem destrava é a Gestão." in _plano(texto)) is not ve_o_formulario


def test_sem_trava_nao_ha_destravamento_nem_o_aviso_da_gestao(client, logado, pedido):
    texto = _abrir(client, pedido)
    assert _formulario_de_destravar(texto, pedido) is None
    assert "Quem destrava é a Gestão." not in _plano(texto)
    assert "Destravar" not in _plano(texto)


def test_destravar_com_origem_pedido_volta_ao_detalhe_e_mostra_a_mensagem(client, logado, pedido):
    _trava_destravavel(pedido)
    resposta = _destravar(client, pedido, motivo="conferi no SCPI", origem="pedido")
    assert resposta.status_code == 302 and resposta.url == _url(pedido)
    assert _abertas(pedido) == 0
    assert f"Pedido {pedido.rotulo} destravado." in _plano(client.get(resposta.url).text)


def test_a_recusa_do_servico_com_origem_pedido_tambem_volta_ao_detalhe(client, logado, pedido):
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")  # sem importação posterior
    resposta = _destravar(client, pedido, motivo="conferi", origem="pedido")
    assert resposta.status_code == 302 and resposta.url == _url(pedido)
    assert _abertas(pedido) == 1
    assert "Atualize os pedidos antes" in _plano(client.get(resposta.url).text)
    sem_motivo = _destravar(client, pedido, motivo="", origem="pedido")
    assert sem_motivo.url == _url(pedido) and _abertas(pedido) == 1
    assert "Informe o motivo do destravamento." in _plano(client.get(sem_motivo.url).text)


def test_com_o_robo_rodando_a_origem_pedido_tambem_volta_ao_detalhe(client, logado, pedido):
    _trava_destravavel(pedido)
    ExecucaoRobo.objects.create(robo="SAIDAS")
    resposta = _destravar(client, pedido, motivo="conferi", origem="pedido")
    assert resposta.status_code == 302 and resposta.url == _url(pedido)
    assert _abertas(pedido) == 1


def test_sem_origem_o_destravamento_continua_voltando_a_aba_entradas(client, logado, pedido):
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    recusa = _destravar(client, pedido, motivo="conferi")
    assert recusa.status_code == 302 and recusa.url == ENTRADAS and _abertas(pedido) == 1
    TravaPedido.objects.update(criada_em=timezone.now() - timedelta(hours=2))
    _importacao_de_pedidos(pedido)
    sucesso = _destravar(client, pedido, motivo="conferi")
    assert sucesso.status_code == 302 and sucesso.url == ENTRADAS and _abertas(pedido) == 0


@pytest.mark.parametrize(
    "origem", ["https://exemplo.invalido/", "//exemplo.invalido/", "entradas", "lancamento", ""]
)
def test_origem_diferente_de_pedido_nunca_vira_redirecionamento(client, logado, pedido, origem):
    _trava_destravavel(pedido)
    resposta = _destravar(client, pedido, motivo="conferi", origem=origem)
    assert resposta.status_code == 302 and resposta.url == ENTRADAS
    assert _abertas(pedido) == 0  # a ação acontece igual: só o destino não muda


def test_o_atendimento_postando_direto_no_destravamento_recebe_403(client, pedido):
    trava = _trava_destravavel(pedido)
    client.force_login(usuario_com(GRUPO_ATENDIMENTO, username="40023"))
    resposta = _destravar(client, pedido, motivo="conferi", origem="pedido")
    assert resposta.status_code == 403
    assert TravaPedido.objects.get(pk=trava.pk).destravada_em is None


# --- Recebimentos em andamento ------------------------------------------------------------------


def _cinco_recebimentos(pedido, usuario):
    """Quatro abertos (um de cada estado), um lançado e um cancelado."""
    preparado = preparar(pedido, usuario, {1: "1"}, nf="801")
    com_erro = preparar(pedido, usuario, {1: "1"}, nf="802")
    em_verificacao = preparar(pedido, usuario, {1: "1"}, nf="803")
    em_lancamento = preparar(pedido, usuario, {1: "1"}, nf="804")
    Recebimento.objects.filter(pk=com_erro.pk).update(status="ERRO")
    Recebimento.objects.filter(pk=em_verificacao.pk).update(status="VERIFICAR")
    Recebimento.objects.filter(pk=em_lancamento.pk).update(status="EM_LANCAMENTO")
    lancado = lancar(preparar(pedido, usuario, {2: "1"}, nf="805"))
    cancelado = preparar(pedido, usuario, {2: "1"}, nf="806")
    assert servicos.cancelar_recebimento(cancelado.pk, usuario, motivo="NF errada").ok
    abertos = [preparado, com_erro, em_verificacao, em_lancamento]
    return [Recebimento.objects.get(pk=r.pk) for r in abertos], lancado, cancelado


def test_recebimentos_em_andamento_listam_so_os_abertos_e_os_cancelados_ficam_recolhidos(
    client, logado, pedido
):
    abertos, lancado, cancelado = _cinco_recebimentos(pedido, logado)
    texto = _abrir(client, pedido)
    andamento = _secao(texto, "Recebimentos em andamento")
    plano = _plano(andamento)
    for recebimento in abertos:
        assert reverse("compras:recebimento", args=[recebimento.pk]) in andamento
        assert recebimento.rotulo in plano and recebimento.nf in plano
    for selo in ("Preparado", "Com erro", "Em verificação", "Em lançamento"):
        assert selo in plano
    assert f"{abertos[0].data_recebimento:%d/%m/%Y}" in plano and logado.username in plano
    # O lançado não está aqui: está em Entregas, com o link.
    assert reverse("compras:recebimento", args=[lancado.pk]) not in andamento
    assert lancado.rotulo not in plano
    entregas = _secao(texto, "Entregas")
    assert reverse("compras:recebimento", args=[lancado.pk]) in entregas
    # Os cancelados, num `details` "Cancelados (K)".
    cancelados = re.search(
        r"<details\b[^>]*>(?:(?!</details>).)*?Cancelados \(1\)(?:(?!</details>).)*</details>",
        andamento,
        re.S,
    )
    assert cancelados and cancelado.rotulo in _plano(cancelados.group(0))
    assert cancelado.rotulo not in _plano(andamento.replace(cancelados.group(0), ""))
    assert reverse("compras:recebimento", args=[cancelado.pk]) not in entregas


def test_sem_recebimento_aberto_nao_ha_a_secao_de_andamento(client, logado, pedido):
    lancar(preparar(pedido, logado, {1: "1"}, nf="811"))
    assert "Recebimentos em andamento" not in _plano(_abrir(client, pedido))


# --- O que o SCPI tem e o Central não -----------------------------------------------------------


@pytest.mark.parametrize(("sem_reserva", "vezes"), [(False, 1), (True, 0)])
def test_a_nota_de_reserva_so_aparece_na_entrada_de_fora_que_reserva(
    client, logado, pedido, sem_reserva, vezes
):
    fora = entrada_fora(pedido, 3500, [(A, "UN", "8")], nf="4321")
    if sem_reserva:
        EntradaForaDoCentral.objects.filter(pk=fora.pk).update(sem_reserva=True)
    texto = _abrir(client, pedido)
    cartao = _plano(_secao(texto, CARTAO_SCPI))
    assert f"003500/{ANO % 100:02d}" in cartao  # a entrada está no cartão, reserve ou não
    assert re.search(rf"{re.escape(A)}\D{{0,6}}8(?!\d)", cartao)
    assert f"{timezone.localdate():%d/%m}" in cartao
    assert _plano(texto).count(RESERVA) == vezes


def test_com_duas_entradas_de_fora_a_nota_de_reserva_aparece_uma_vez(client, logado, pedido):
    entrada_fora(pedido, 3500, [(A, "UN", "8")], nf="4321")
    sem_reserva = entrada_fora(pedido, 3501, [(B, "UN", "2")], nf="4322")
    EntradaForaDoCentral.objects.filter(pk=sem_reserva.pk).update(sem_reserva=True)
    plano = _plano(_abrir(client, pedido))
    assert plano.count(RESERVA) == 1
    assert f"003500/{ANO % 100:02d}" in plano and f"003501/{ANO % 100:02d}" in plano


def test_as_diferencas_para_o_scpi_ficam_no_cartao_do_scpi_e_nao_em_entregas(
    client, logado, pedido
):
    texto = _abrir(client, pedido)
    diferenca = "Quantidade no SCPI sem entrega identificada no Central: 50 UN (item 1)"
    assert diferenca in _plano(_secao(texto, CARTAO_SCPI))
    entregas = _plano(_secao(texto, "Entregas"))
    assert "Nenhuma entrega identificada no Central." in entregas
    assert "sem entrega identificada no Central:" not in entregas


def test_sem_entrada_de_fora_nem_diferenca_nao_ha_o_cartao_do_scpi(client, logado):
    pedido = importar_pedido([{"item": 1, "codigo": A}])  # nada entrou, nada veio de fora
    assert CARTAO_SCPI not in _plano(_abrir(client, pedido))


def test_a_origem_das_entregas_e_central_com_link_ou_scpi_fora_do_central(client, logado, pedido):
    lancado = lancar(preparar(pedido, logado, {2: "1"}, nf="821"))
    entrada_fora(pedido, 3502, [(A, "UN", "2")], nf="")
    entregas = _celulas(_secao(_abrir(client, pedido), "Entregas"))
    do_central = next(c for c in entregas if lancado.rotulo in " ".join(c))
    de_fora = next(c for c in entregas if f"003502/{ANO % 100:02d}" in " ".join(c))
    assert reverse("compras:recebimento", args=[lancado.pk]) in do_central[1]
    assert "Central" in _plano(do_central[1]) and "SCPI" not in _plano(do_central[1])
    assert "SCPI" in _plano(de_fora[1]) and "Fora do Central" in _plano(de_fora[1])
    assert _plano(de_fora[2]) == "Sem NF"


# --- Itens --------------------------------------------------------------------------------------


def test_a_tabela_dos_itens_tem_dois_grupos_e_as_colunas_do_contrato(client, logado, pedido):
    itens = _secao(_abrir(client, pedido), "Itens")
    grupos = re.findall(r'<th[^>]*scope="colgroup"[^>]*>(.*?)</th>', itens, re.S)
    assert [g for g in map(_plano, grupos) if g] == ["No SCPI", "No Central"]
    colunas = re.findall(r'<th[^>]*scope="col"[^>]*>(.*?)</th>', itens, re.S)
    assert list(map(_plano, colunas)) == COLUNAS
    assert 'data-rotulo="' in itens  # até 1024px cada valor leva o seu rótulo


def test_a_tabela_dos_itens_nao_tem_a_coluna_ultima_entrega_e_o_central_tem_tres_colunas(
    client, logado, pedido
):
    texto = _abrir(client, pedido)
    itens = _secao(texto, "Itens")
    assert "Últ. entrega" not in texto and 'data-rotulo="Última entrega"' not in texto
    assert re.search(
        r'<colgroup span="2"></colgroup><colgroup span="4"></colgroup><colgroup span="3">', texto
    )
    grupos = re.findall(r'<th[^>]*scope="colgroup"([^>]*)>', itens)
    assert [re.search(r'colspan="(\d)"', g).group(1) for g in grupos] == ["4", "3"]


def test_o_titulo_dos_itens_fica_na_linha_dos_grupos_e_a_secao_o_referencia(client, logado, pedido):
    texto = _abrir(client, pedido)
    secao = re.search(r'<section[^>]*aria-labelledby="titulo-itens"[^>]*>', texto)
    assert secao
    assert texto.count('id="titulo-itens"') == 1
    linha = re.search(r'<tr class="tabela-grupos">(.*?)</tr>', texto, re.S).group(1)
    titulo = re.search(r'<h2[^>]*id="titulo-itens"[^>]*>(.*?)</h2>', linha, re.S)
    assert titulo and _plano(titulo.group(1)) == "Itens (2)"
    assert re.search(r'<td[^>]*colspan="2"[^>]*>\s*<h2', linha)  # no lugar da célula vazia
    assert "<h2" not in texto[secao.end() : texto.index("<table")]  # nada acima da tabela


def test_o_titulo_dos_itens_continua_um_h2_fora_da_tabela_sem_material(client, logado):
    texto = _abrir(client, _so_servicos())
    assert re.search(r'<h2[^>]*id="titulo-itens"[^>]*>\s*Itens\s*</h2>', texto)
    assert 'aria-labelledby="titulo-itens"' in texto and "tabela-itens" not in texto


def _td(texto: str, rotulo: str, *, nth: int = 0) -> str:
    """A abertura da `td` da tabela dos itens com o `data-rotulo` que começa por `rotulo`."""
    abertas = re.findall(rf'<td[^>]*data-rotulo="{rotulo}[^"]*"[^>]*>', _secao(texto, "Itens"))
    return abertas[nth]


def test_o_recebido_leva_a_data_da_ultima_entrega_como_dica_e_texto_para_o_leitor(client, logado):
    ontem = timezone.localdate() - timedelta(days=1)
    pedido = _um_material()
    lancar(preparar(pedido, logado, {1: "10"}, nf="701", data=ontem))
    texto = _abrir(client, pedido)
    celula = _linha_do_material(texto, A)[6]
    assert _plano(celula).startswith("10")
    completa = f"Última entrega do item em {ontem:%d/%m/%Y}"
    # O mouse lê o `data-dica` da célula; o leitor de tela e o modo sem mouse, o `cel-nota`.
    assert f'data-dica="{completa}"' in _td(texto, "Recebido")
    assert (
        'class="dica-valor" tabindex="0" data-dica-foco '
        'aria-describedby="nota-1-recebido-1">10</span>' in celula
    )
    assert re.search(
        rf'<span class="cel-sub cel-nota" id="nota-1-recebido-1">{completa}</span>', celula
    )


def test_a_ultima_entrega_do_item_vem_tambem_da_entrada_de_fora_com_recebido_zero(client, logado):
    pedido = _um_material()
    hoje = timezone.localdate()
    entrada_fora(pedido, 3500, [(A, "UN", "8")], nf="4321", data=hoje - timedelta(days=2))
    texto = _abrir(client, pedido)
    celula = _linha_do_material(texto, A)[6]
    nota = f"Última entrega do item em {hoje - timedelta(days=2):%d/%m/%Y}"
    assert _plano(celula).startswith("0")  # o Central não recebeu nada
    assert f'data-dica="{nota}"' in _td(texto, "Recebido")
    assert f'id="nota-1-recebido-1">{nota}</span>' in celula
    assert 'aria-describedby="nota-1-recebido-1"' in celula


def test_o_recebido_sem_entrega_nao_tem_dica_nem_nota(client, logado):
    pedido = _um_material()
    texto = _abrir(client, pedido)
    celula = _linha_do_material(texto, A)[6]
    assert "Última entrega" not in celula and "cel-nota" not in celula
    assert "data-dica" not in _td(texto, "Recebido") and "dica-valor" not in celula


def test_o_recebido_do_item_por_valor_nao_tem_dica_de_entrega(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100", "ja_entrou": "30"},
            {"item": 2, "codigo": B, "quantidade": "300", "controle": "T"},
        ]
    )
    celula = _linha_do_material(_abrir(client, pedido), B)[6]
    assert "Última entrega" not in celula and _plano(celula) == "—"


def test_o_codigo_e_o_nome_do_material_sao_botoes_que_copiam(client, logado, pedido):
    texto = _abrir(client, pedido)
    celula = _linha_do_material(texto, A)[1]
    assert re.search(
        rf'<button type="button" class="copiavel mono" data-copiar="{A}" '
        rf'data-copiar-o-que="Código" aria-label="Copiar código {A}">{A}</button>',
        celula,
    )
    assert re.search(
        rf'<button type="button" class="copiavel copiavel-nome" data-copiar="MATERIAL {A}" '
        rf'data-copiar-o-que="Nome" aria-label="Copiar nome MATERIAL {A}">MATERIAL {A}</button>',
        celula,
    )
    # A linha cortável é uma só; o aviso do "Copiado" tem a região de leitor de tela e o chip.
    assert celula.count("data-material-linha") == 1
    assert 'role="status" data-copiado-voz' in texto and "data-copiado-aviso" in texto
    cabeca = texto[: texto.index("</head>")]
    assert re.search(r'<script src="[^"]*compras/js/itens\.js" defer></script>', cabeca)


def test_a_linha_do_material_so_corta_na_tabela_larga_e_o_toque_abre_a_dica(client, logado, pedido):
    celula = _linha_do_material(_abrir(client, pedido), A)[1]
    linha = re.search(r"<span class=\"material-linha\"[^>]*>", celula).group(0)
    assert 'data-dica-min-largura="1025"' in linha  # a dica do corte só vale acima de 1024px
    assert "data-dica-sem-toque" not in linha  # o toque no nome abre a dica e também copia
    css = (
        Path(__file__).resolve().parent.parent / "compras/static/compras/css/compras.css"
    ).read_text()
    # As reticências (nowrap) estão só na tabela larga; até 1024px o nome quebra e aparece inteiro.
    assert re.search(r"@media \(min-width: 1025px\) \{[^@]*copiavel-nome \{[^}]*nowrap", css)
    fora = re.sub(r"@media \(min-width: 1025px\) \{.*?\n\}", "", css, flags=re.S)
    assert "copiavel-nome" not in fora and "material-linha" not in fora


def test_o_material_oculto_tem_so_o_botao_do_codigo_e_a_ressalva_fica_embaixo(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100", "ja_entrou": "30"},
            {"item": 2, "codigo": B, "quantidade": "20"},
        ]
    )
    Material.objects.filter(codigo=B).update(oculto=True)
    celula = _linha_do_material(_abrir(client, pedido), B)[1]
    assert celula.count("<button") == 1 and "Copiar nome" not in celula
    # A ressalva fica fora da linha cortável: é um bloco próprio abaixo dela.
    linha = re.search(r"<span class=\"material-linha\".*?</span>", celula, re.S).group(0)
    assert "Indisponível" not in linha and "Indisponível" in celula


def test_as_celulas_com_nota_usam_a_dica_propria_sem_title_e_focavel_so_no_valor(client, logado):
    ontem = timezone.localdate() - timedelta(days=1)
    pedido = importar_pedido(
        [{"item": 1, "codigo": A, "quantidade": "100", "ja_entrou": "30", "anulado": "10"}],
        data=timezone.localdate() - timedelta(days=5),
    )
    lancar(preparar(pedido, logado, {1: "10"}, nf="701", data=ontem))
    texto = _abrir(client, pedido)
    tabela = _secao(texto, "Itens")
    assert "title=" not in tabela  # nenhum `title` nativo: a dica é a `data-dica`
    celulas = _linha_do_material(texto, A)
    for indice in (2, 6):  # Pedido (anulado) e Recebido (última entrega)
        assert 'class="dica-valor" tabindex="0" data-dica-foco' in celulas[indice]
        assert celulas[indice].count("tabindex") == 1  # só o valor, nunca a célula toda
    # A célula com dica só vale acima de 1024px; o texto segue no DOM para o leitor de tela.
    for rotulo in ("Pedido", "Recebido"):
        abertura = _td(texto, rotulo)
        assert "data-dica=" in abertura and 'data-dica-min-largura="1025"' in abertura
    # Sem nota, nada de dica nem de tabindex.
    assert "tabindex" not in celulas[3] and "data-dica" not in _td(texto, "Saldo")
    # O script da dica e o do item estão no <head>, com defer.
    cabeca = texto[: texto.index("</head>")]
    assert re.search(r'<script src="[^"]*interface/js/dica\.js" defer></script>', cabeca)


def test_o_estoque_pelo_outro_codigo_vira_dica_e_o_codigo_consultado_e_texto(client, logado):
    novo = "006.011.021"
    pedido = importar_pedido([{"item": 1, "codigo": A, "quantidade": "100"}])
    Material.objects.filter(codigo=A).update(oculto=True)
    Material.objects.create(
        codigo=novo, nome="NOVO", unidade="CX", estoque=Decimal("12"), estoque_em=timezone.now()
    )
    ParDePara.objects.create(antigo=A, novo=novo, fator=1)
    texto = _abrir(client, pedido)
    celula = _linha_do_material(texto, A)[5]
    assert f'data-dica="estoque pelo código {novo}"' in _td(texto, "Estoque atual")
    # O texto visível leva o código em mono; a dica (`data-dica`) o leva como texto puro.
    assert (
        f'<span class="cel-sub cel-nota" id="nota-1-estoque-1">estoque pelo código '
        f'<span class="mono">{novo}</span></span>'
    ) in celula
    assert _plano(celula).startswith("12 CX")
    assert (
        'class="dica-valor" tabindex="0" data-dica-foco '
        'aria-describedby="nota-1-estoque-1">12 CX</span>' in celula
    )


def test_a_posicao_do_item_ausente_vira_dica_no_ja_entrou(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100"},
            {"item": 2, "codigo": B, "quantidade": "20"},
        ]
    )
    posicao = consultas.ultima_importacao_pedidos(pedido.exercicio)
    sumico = Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        inicio=posicao.inicio + timedelta(days=1),
    )
    item = pedido.itens.get(item=2)
    item.ausente_desde = sumico
    item.save()
    texto = _abrir(client, pedido)
    nota = f"posição de {_local(posicao.inicio, '%d/%m/%Y')}"
    assert f'data-dica="{nota}"' in _td(texto, "Já entrou", nth=1)
    assert "data-dica" not in _td(texto, "Já entrou", nth=0)


def test_anulado_e_subpedido_viram_notas_so_quando_diferentes_de_zero(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100", "anulado": "10", "pedida": "5"},
            {"item": 2, "codigo": B, "quantidade": "20"},
        ]
    )
    texto = _abrir(client, pedido)
    com_notas = _plano(_linha_do_material(texto, A)[2])
    assert "10 anulados" in com_notas and "subpedido 5" in com_notas
    assert _plano(_linha_do_material(texto, B)[2]) == "20 UN"
    itens = _plano(_secao(texto, "Itens"))
    assert itens.count("anulados") == 1 and itens.count("subpedido") == 1
    # As notas da coluna Pedido são o `data-dica` da célula (as duas juntas) e o texto do leitor,
    # não linhas a mais; o item sem notas não tem dica.
    assert 'data-dica="10 anulados; subpedido 5"' in _td(texto, "Pedido", nth=0)
    celula = _linha_do_material(texto, A)[2]
    assert (
        'class="dica-valor" tabindex="0" data-dica-foco '
        'aria-describedby="nota-1-pedido-1 nota-1-pedido-2">100 UN</span>' in celula
    )
    assert celula.count("cel-nota") == 2
    assert "data-dica" not in _td(texto, "Pedido", nth=1)


def test_o_item_nao_tem_mais_o_disponivel_por_linha(client, logado, pedido):
    texto = _abrir(client, pedido)
    assert "Disponível" not in _plano(_secao(texto, "Itens"))
    assert ">Disponível</span>" not in texto  # nem no topo: os botões de receber respondem


def test_o_selo_da_disponibilidade_aparece_quando_o_pedido_nao_esta_disponivel(client, logado):
    pedido = importar_pedido([{"item": 1, "codigo": A}])
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    texto = _abrir(client, pedido)
    topo = texto[: texto.index('id="titulo-itens"')]
    assert re.search(r'class="selo selo-aviso">\s*Travado\s*<', topo)


def test_a_linha_do_material_tem_nome_ja_entrou_saldo_estoque_e_a_numeracao_original(
    client, logado
):
    agora = timezone.now()
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": SERVICO_1, "quantidade": "1"},
            {"item": 2, "codigo": A, "quantidade": "100", "ja_entrou": "30"},
        ]
    )
    Material.objects.filter(codigo=A).update(estoque=Decimal("12"), estoque_em=agora)
    texto = _abrir(client, pedido)
    posicao = consultas.ultima_importacao_pedidos(pedido.exercicio).inicio
    celulas = _linha_do_material(texto, A)
    assert _plano(celulas[0]) == "2"  # a numeração do SCPI, não a posição entre os materiais
    assert _plano(celulas[1]).startswith(f"{A} MATERIAL {A}")
    # A posição do item presente é a do grupo No SCPI: não se repete na linha.
    assert _plano(celulas[3]) == "30"
    assert f"No SCPI · posição de {_local(posicao, '%d/%m %H:%M')}" in _plano(texto)
    assert _plano(celulas[4]) == "70"
    # A data do estoque, a mesma em todos os materiais, vai na aba "No SCPI" e no rótulo.
    assert _plano(celulas[5]) == "12 UN"
    em = _local(agora, "%d/%m")
    assert f"No SCPI · estoque em {em}" in _plano(_secao(texto, "Itens"))
    assert f'data-rotulo="Estoque atual em {em}"' in texto
    assert _plano(celulas[6]) == "0"  # nada recebido pelo Central
    assert "Última entrega" not in _plano(celulas[6])  # e, sem recebido, nenhuma dica de entrega
    assert _plano(celulas[8]) == "70"  # o saldo livre


def test_o_item_por_valor_tem_traco_no_central_e_a_nota_de_controle(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100", "ja_entrou": "30"},
            {"item": 2, "codigo": B, "quantidade": "300", "controle": "T"},
        ]
    )
    celulas = _linha_do_material(_abrir(client, pedido), B)
    assert "Controle por valor" in _plano(celulas[1])
    assert _plano(celulas[2]).startswith("300")  # os valores do SCPI continuam
    assert [_plano(celulas[n]) for n in (6, 8)] == ["—", "—"]  # recebido e livre


def test_o_saldo_livre_so_fica_em_destaque_quando_o_pedido_aceita_recebimento(
    client, logado, pedido
):
    destacado = _linha_do_material(_abrir(client, pedido), A)[8]
    assert "<strong>50</strong>" in destacado
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    apagado = _linha_do_material(_abrir(client, pedido), A)[8]
    assert _plano(apagado) == "50" and "<strong>" not in apagado


def test_o_material_indisponivel_leva_o_motivo_como_nota_e_o_outro_nao(client, logado, pedido):
    Material.objects.filter(codigo=B).update(oculto=True)
    texto = _abrir(client, pedido)
    motivo = "Indisponível: o material está oculto no cadastro"
    assert motivo in _plano(_linha_do_material(texto, B)[1])
    assert "Indisponível" not in _plano(_linha_do_material(texto, A)[1])


def test_o_item_ausente_diz_desde_quando_e_de_que_posicao_sao_os_numeros(client, logado, pedido):
    posicao = pedido.atualizado_por
    sumico = Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        inicio=posicao.inicio + timedelta(days=1),
    )
    item = pedido.itens.get(item=2)
    item.ausente_desde = sumico
    item.save()
    esperado = (
        f"Item ausente do relatório desde {_local(sumico.inicio, '%d/%m/%Y')}; "
        f"os números são os da última posição, de {_local(posicao.inicio, '%d/%m/%Y')}"
    )
    texto = _abrir(client, pedido)
    assert esperado in _plano(_linha_do_material(texto, B)[1])
    assert "Item ausente" not in _plano(_linha_do_material(texto, A)[1])
    # Só o item ausente repete a posição junto do "Já entrou": ela difere da do grupo No SCPI.
    assert f"posição de {_local(posicao.inicio, '%d/%m/%Y')}" in _plano(
        _linha_do_material(texto, B)[3]
    )
    assert "posição de" not in _plano(_linha_do_material(texto, A)[3])


def test_a_data_do_estoque_fica_na_linha_so_quando_difere_das_outras(client, logado):
    pedido = importar_pedido([{"item": 1, "codigo": A}, {"item": 2, "codigo": B}])
    agora = timezone.now()
    antes = agora - timedelta(days=5)
    Material.objects.filter(codigo=A).update(estoque=Decimal("3"), estoque_em=agora)
    Material.objects.filter(codigo=B).update(estoque=Decimal("4"), estoque_em=antes)
    texto = _abrir(client, pedido)
    assert _plano(_linha_do_material(texto, A)[5]) == f"3 UN estoque de {_local(agora, '%d/%m')}"
    assert _plano(_linha_do_material(texto, B)[5]) == f"4 UN estoque de {_local(antes, '%d/%m')}"
    itens = _secao(texto, "Itens")
    assert "estoque em" not in _plano(itens).lower() and "data-estoque-em" not in itens
    # A nota é o `data-dica` da célula (a mesma que o leitor de tela lê), não uma linha a mais.
    celula = _td(texto, "Estoque atual")
    assert f'data-dica="estoque de {_local(agora, "%d/%m")}"' in celula
    assert (
        'class="dica-valor" tabindex="0" data-dica-foco '
        'aria-describedby="nota-1-estoque-1">3 UN</span>' in _linha_do_material(texto, A)[5]
    )


def test_os_servicos_ficam_num_details_depois_dos_materiais_e_aberto_sem_material(client, logado):
    resumo = "Serviços (2) · só no SCPI, não se recebem pelo Central"
    misto = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100"},
            {"item": 2, "codigo": SERVICO_1, "quantidade": "7", "ja_entrou": "3"},
            {"item": 3, "codigo": SERVICO_2, "quantidade": "1", "controle": "T"},
        ]
    )
    texto = _abrir(client, misto)
    recolhido = re.search(r"<details\b([^>]*)>((?:(?!</details>).)*?)" + SERVICO_1, texto, re.S)
    assert recolhido and resumo in _plano(recolhido.group(2))
    assert "open" not in recolhido.group(1)  # com material, o details vem fechado
    assert texto.count('<tr class="texto-secundario texto-pequeno">') == 2
    linha = next(c for c in _celulas(texto) if SERVICO_1 in " ".join(c))
    plano = _plano(" ".join(linha))
    assert "Serviço · " + SERVICO_1 in plano
    # Pedido 7, já entrou 3 e saldo 4 (o item é o 2).
    assert {"7", "3", "4"} <= set(re.findall(r"\b\d+\b", plano.replace(SERVICO_1, "")))
    # Sem material nenhum, o details abre sozinho (outro pedido: reimportar o mesmo número
    # deixaria o SERVICO_2 do misto ausente, e o serviço ausente conta em K).
    texto = _abrir(client, _so_servicos(numped=f"00999/{ANO % 100:02d}"))
    aberto = re.search(r"<details\b([^>]*)>((?:(?!</details>).)*?)" + SERVICO_1, texto, re.S)
    assert aberto and re.search(r"\bopen\b", aberto.group(1))
    assert resumo in _plano(aberto.group(2))


# --- Ordem das seções e a linha do tempo --------------------------------------------------------


def test_com_o_pedido_concluido_as_entregas_vem_antes_dos_itens(client, logado):
    pedido, _ = _concluido(logado)
    texto = _abrir(client, pedido)
    assert _titulo(texto, "Entregas").start() < _titulo(texto, "Itens").start()


def test_nos_outros_estados_os_itens_vem_antes_das_entregas(client, logado, pedido):
    lancar(preparar(pedido, logado, {1: "1"}, nf="831"))
    texto = _abrir(client, pedido)
    assert _titulo(texto, "Itens").start() < _titulo(texto, "Entregas").start()
    tirar_da_importacao(pedido)  # ausente e não concluído (o item 2 não foi recebido)
    texto = _abrir(client, pedido)
    assert _titulo(texto, "Itens").start() < _titulo(texto, "Entregas").start()


def test_a_pagina_inteira_continua_com_a_linha_do_tempo_que_o_medir_compras_le(
    client, logado, pedido
):
    from scripts.medir_compras import RE_EVENTO, RE_PROXIMO

    importacao = _importacao_de_pedidos(pedido)
    inicio = timezone.now() - timedelta(days=30)
    TransicaoPedido.objects.bulk_create(
        TransicaoPedido(
            pedido=pedido,
            importacao=importacao,
            momento=inicio + timedelta(minutes=i // 4),
            tipo=("SAIU", "VOLTOU")[i % 2],
        )
        for i in range(150)
    )
    texto = _abrir(client, pedido)
    eventos = RE_EVENTO.findall(texto)
    assert len(eventos) == 100 and len(set(eventos)) == 100
    proximo = RE_PROXIMO.search(texto)
    assert proximo
    caminho = html.unescape(proximo.group(1))
    assert caminho.startswith(reverse("compras:pedido_historico", args=[pedido.pk]) + "?antes=")
    assert re.search(r'<ol class="linha-tempo"[^>]*>\s*<li class="linha-tempo-evento"', texto)
    assert re.search(
        r'<li class="linha-tempo-mais">\s*<button[^>]*hx-target="closest li"[^>]*>'
        r"Ver eventos anteriores</button>",
        texto,
    )
    assert "Histórico completo desde" in _plano(texto)


# --- Item ausente no balanço e serviço ausente (rodada de correção 1) ----------------------


def _ausentar(pedido, *numeros) -> Importacao:
    """Os itens saem do relatório numa importação nova (o 07.13 filtrado tira o item sem saldo)."""
    sumico = Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        inicio=timezone.now() + timedelta(minutes=5),
    )
    for numero in numeros:
        item = pedido.itens.get(item=numero)
        item.ausente_desde = sumico
        item.save()
    return sumico


def test_o_servico_ausente_continua_na_lista_e_em_k_com_a_nota_de_ausente(client, logado):
    pedido = _misto()
    sumico = _ausentar(pedido, 5)
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    assert "Serviços (2) · só no SCPI, não se recebem pelo Central" in plano
    assert texto.count('<tr class="texto-secundario texto-pequeno">') == 2
    linha = _plano(" ".join(next(c for c in _celulas(texto) if SERVICO_2 in " ".join(c))))
    assert f"Item ausente do relatório desde {_local(sumico.inicio, '%d/%m/%Y')}" in linha
    assert "os números são os da última posição" in linha
    assert _balanco(texto)["Pedido"].startswith("3 itens e 2 serviços")


def test_o_pedido_so_de_servicos_que_saiu_do_relatorio_nunca_fica_sem_itens(client, logado):
    pedido = _so_servicos()
    _ausentar(pedido, 1, 2)
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    assert "Nenhum item neste pedido." not in plano and "0 itens" not in plano
    assert "Serviços (2) · só no SCPI, não se recebem pelo Central" in plano
    saldos = _balanco(texto, SCPI)
    assert saldos["Pedido"].startswith("2 serviços")
    assert saldos["Já entrou"].startswith("1 de 2 serviços")  # o último valor guardado conta
    assert saldos["Saldo a entregar"].startswith("0 de 2 serviços")  # fora do relatório
    assert SO_SERVICOS in plano and "Livre para receber" not in plano


def test_o_item_ausente_conta_em_m_pedido_e_ja_entrou_mas_nao_no_saldo_nem_no_livre(client, logado):
    pedido = _misto()
    _ausentar(pedido, 1)  # o item 1 tinha 30 que já entraram e saldo 70
    saldos = _balanco(_abrir(client, pedido))
    assert saldos["Pedido"].startswith("3 itens")
    assert saldos["Já entrou"].startswith("2 de 3 itens")
    assert saldos["Saldo a entregar"].startswith("2 de 3 itens")
    assert saldos["Livre para receber"].startswith("2 de 3 itens")


def test_o_unico_material_ausente_mostra_traco_e_a_nota_no_saldo_e_no_livre(client, logado):
    pedido = _um_material()
    sumico = _ausentar(pedido, 1)
    saldos = _balanco(_abrir(client, pedido))
    desde = _local(sumico.inicio, "%d/%m")
    assert _comeca_com(saldos["Já entrou"], "30")  # o último valor guardado
    for rotulo in ("Saldo a entregar", "Livre para receber"):
        assert saldos[rotulo].startswith("—"), rotulo
        assert f"ausente do relatório desde {desde}" in saldos[rotulo]


def test_o_balanco_do_pedido_concluido_ausente_usa_a_ultima_posicao_e_nao_tem_livre(client, logado):
    pedido, _ = _concluido(logado)
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    # A última importação que trouxe o pedido (quem some só ganha `ausente_desde`).
    pedido.refresh_from_db()
    ultima = pedido.atualizado_por
    assert ultima.inicio < pedido.ausente_desde.inicio
    assert f"No SCPI · última posição de {_local(ultima.inicio, '%d/%m %H:%M')}" in plano
    assert "No SCPI · posição de" not in plano
    assert "Conclusão deduzida pelos recebimentos do Central." in plano
    livre = _balanco(texto, marca="No SCPI · última posição de")["Livre para receber"]
    assert livre.startswith("—") and not _comeca_com(livre, "10")
    # Os números do item são os da última posição do pedido, que o grupo No SCPI já diz.
    assert "posição de" not in _plano(_linha_do_material(texto, C)[3])


def test_o_livre_para_receber_conta_so_o_item_sem_motivo_de_indisponibilidade(
    client, logado, pedido
):
    Material.objects.filter(codigo=B).update(oculto=True)
    saldos = _balanco(_abrir(client, pedido))
    assert saldos["Saldo a entregar"].startswith("2 de 2 itens")
    assert saldos["Livre para receber"].startswith("1 de 2 itens")


def test_com_o_robo_rodando_o_destravamento_fica_para_depois_e_sem_formulario(
    client, logado, pedido
):
    servicos.travar_pedido(pedido.pk, "TELA", "O SCPI mudou: item 1.")
    ExecucaoRobo.objects.create(robo="SAIDAS")
    texto = _abrir(client, pedido)
    assert "O destravamento fica disponível quando o lançamento terminar." in _plano(texto)
    assert _formulario_de_destravar(texto, pedido) is None
    assert "Quem destrava é a Gestão." not in _plano(texto)


def test_o_unico_material_por_valor_usa_a_contagem_e_nao_as_quantidades(client, logado):
    pedido = importar_pedido([{"item": 1, "codigo": A, "quantidade": "300", "controle": "T"}])
    saldos = _balanco(_abrir(client, pedido))
    assert saldos["Pedido"].startswith("1 item") and "UN" not in saldos["Pedido"]
    assert saldos["Já entrou"].startswith("0 de 1 item")
    assert saldos["Saldo a entregar"].startswith("1 de 1 item")
    for rotulo in ("Recebido", "Reservado", "Livre para receber"):
        assert saldos[rotulo].startswith("0 de 1 item"), rotulo


def test_o_unico_material_indisponivel_diz_no_topo_por_que_nao_se_recebe(client, logado):
    pedido = _um_material()
    Material.objects.filter(codigo=A).update(oculto=True)
    texto = _abrir(client, pedido)
    livre = _balanco(texto)["Livre para receber"]
    assert _comeca_com(livre, "0")
    assert "Indisponível: o material está oculto no cadastro" in livre
    assert "Receber total" not in _plano(texto)


def test_varios_materiais_todos_indisponiveis_dizem_no_topo_que_nenhum_se_recebe(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "10"},
            {"item": 2, "codigo": B, "quantidade": "5"},
        ]
    )
    Material.objects.filter(codigo__in=[A, B]).update(oculto=True)
    livre = _balanco(_abrir(client, pedido))["Livre para receber"]
    assert _comeca_com(livre, "0")
    assert "nenhum item pode ser recebido agora" in livre


# --- Pedido que voltou ao relatório e última posição sem data (rodada de correção 2) --------


def test_o_pedido_que_voltou_ao_relatorio_mostra_a_posicao_de_hoje_e_nao_a_ultima(
    client, logado, pedido
):
    tirar_da_importacao(pedido)
    pedido_padrao()  # a importação seguinte o traz de novo: `ausente_desde` volta a nulo
    pedido.refresh_from_db()
    assert pedido.ausente_desde_id is None
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    ultima = consultas.ultima_importacao_pedidos(pedido.exercicio)
    assert f"No SCPI · posição de {_local(ultima.inicio, '%d/%m %H:%M')}" in plano
    assert "última posição" not in plano
    assert "Ausente do relatório desde" not in plano
    assert "Item ausente" not in plano
    # Os números voltam a contar no saldo e no livre para receber.
    saldos = _balanco(texto)
    assert saldos["Saldo a entregar"].startswith("2 de 2 itens")
    assert not saldos["Livre para receber"].startswith("—")


def test_o_item_ausente_sem_posicao_conhecida_nao_inventa_a_data(client, logado, pedido):
    sumico = Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA, situacao=Importacao.Situacao.SUCESSO, exercicio=ANO
    )
    ItemPedidoCompra.objects.filter(pedido=pedido, item=1).update(ausente_desde=sumico)
    # Nenhuma importação anterior do exercício registrado: a posição dos números não se prova.
    Importacao.objects.filter(tipo=Importacao.Tipo.PEDIDOS_COMPRA).exclude(pk=sumico.pk).update(
        exercicio=None
    )
    linha = _plano(" ".join(_linha_do_material(_abrir(client, pedido), A)))
    assert "os números são os da última posição" in linha
    assert "última posição, de" not in linha
    assert "posição de" not in linha


# --- Revisão do PR 29 ------------------------------------------------------------------------


def test_servico_q_com_cadastro_e_saldo_nao_abre_o_recebimento(client, logado):
    # O importador cria o `Material` visível de cada código: o serviço tem cadastro e saldo.
    pedido = importar_pedido([{"item": 1, "codigo": SERVICO_1, "quantidade": "3"}])
    plano = _plano(_abrir(client, pedido))
    assert SO_SERVICOS in plano
    assert "Receber total" not in plano and "Receber parcial" not in plano


def test_so_materiais_por_valor_dizem_no_topo_por_que_nao_se_recebe(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "300", "controle": "T"},
            {"item": 2, "codigo": B, "quantidade": "50", "controle": "T"},
        ]
    )
    texto = _abrir(client, pedido)
    livre = _balanco(texto)["Livre para receber"]
    assert "controlados por valor: o Central não os recebe" in livre
    assert "Receber total" not in _plano(texto)


def test_a_entrada_de_fora_mostra_a_quantidade_com_todas_as_casas(client, logado, pedido):
    entrada_fora(pedido, 3500, [(A, "UN", "0.0001")], nf="4321")
    cartao = _plano(_secao(_abrir(client, pedido), CARTAO_SCPI))
    assert re.search(rf"{re.escape(A)}\D{{0,6}}0,0001(?!\d)", cartao)


@pytest.mark.parametrize(
    ("valor", "casas", "texto"),
    [
        ("0.0001", 6, "0,0001"),
        (Decimal("6.000000"), 6, "6"),
        (Decimal("1234.5"), 6, "1.234,5"),
        ("0.0001", 3, "0"),
    ],
)
def test_o_filtro_quantidade_aceita_mais_casas(valor, casas, texto):
    from interface.templatetags.interface_extras import quantidade

    assert quantidade(valor, casas) == texto


# --- Revisão do PR 29, segunda rodada ------------------------------------------------------------

CONCLUIDO_SCPI = "Concluído no SCPI: nada a entregar."
DEDUZIDA = "Conclusão deduzida pelos recebimentos do Central."
RESSALVA_VALOR = "Os itens controlados por valor não entram nesta conclusão."
RESSALVA_DEDUZIDA = "Vale só para as linhas que o Central conhece"
RESSALVA_ANULADO = "Parte do pedido foi anulada:"


@pytest.fixture
def modo_completo(monkeypatch):
    """O modo completo (P1): só nele o pedido presente e zerado é "Concluído" pelo SCPI."""
    monkeypatch.setattr(consultas, "modo_do_exercicio", lambda exercicio: situacao_pedido.COMPLETO)


def _tudo_entrou(*itens):
    """Itens por quantidade que entraram inteiros (saldo zero no SCPI)."""
    return importar_pedido(
        [
            {"item": n, "codigo": codigo, "quantidade": "10", "ja_entrou": "10", **extra}
            for n, (codigo, extra) in enumerate(itens, start=1)
        ]
    )


def test_o_concluido_diz_so_o_que_o_scpi_prova_e_nunca_que_tudo_entrou(
    client, logado, modo_completo
):
    pedido = _tudo_entrou((A, {}), (B, {}))
    texto = _abrir(client, pedido)
    plano = _plano(texto)
    assert "aviso-ok" in texto
    assert CONCLUIDO_SCPI in plano
    assert "Tudo o que foi pedido entrou" not in plano
    assert DEDUZIDA not in plano
    for ressalva in (RESSALVA_ANULADO, RESSALVA_VALOR, RESSALVA_DEDUZIDA):
        assert ressalva not in plano


def test_o_concluido_com_quantidade_anulada_diz_quantos_itens_foram_anulados(
    client, logado, modo_completo
):
    um = _tudo_entrou((A, {}), (B, {"anulado": "2", "ja_entrou": "8"}))
    assert f"{RESSALVA_ANULADO} 1 item com quantidade anulada." in _plano(_abrir(client, um))
    dois = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "10", "anulado": "2", "ja_entrou": "8"},
            {"item": 2, "codigo": B, "quantidade": "10", "anulado": "10"},
        ],
        numped=f"00515/{ANO % 100:02d}",
    )
    plano = _plano(_abrir(client, dois))
    assert f"{RESSALVA_ANULADO} 2 itens com quantidade anulada." in plano
    assert CONCLUIDO_SCPI in plano


def test_o_concluido_com_item_por_valor_diz_que_ele_nao_entra_na_conclusao(
    client, logado, modo_completo
):
    pedido = _tudo_entrou((A, {}), (B, {"controle": "T"}))
    plano = _plano(_abrir(client, pedido))
    assert CONCLUIDO_SCPI in plano and RESSALVA_VALOR in plano
    assert plano.count(RESSALVA_VALOR) == 1


def test_a_conclusao_deduzida_tem_o_titulo_e_a_ressalva_das_linhas_conhecidas(client, logado):
    pedido, recebimento = _concluido(logado)
    plano = _plano(_abrir(client, pedido))
    assert DEDUZIDA in plano and CONCLUIDO_SCPI not in plano
    assert RESSALVA_DEDUZIDA in plano
    assert f"Última entrega em {recebimento.data_recebimento:%d/%m/%Y}." in plano
    assert RESSALVA_VALOR not in plano and RESSALVA_ANULADO not in plano


def test_a_divergencia_de_um_servico_aparece_no_cartao_do_scpi(client, logado):
    pedido = _so_servicos()
    plano = _plano(_secao(_abrir(client, pedido), CARTAO_SCPI))
    # O serviço 1 entrou 1 no SCPI e nada foi identificado no Central.
    assert "Quantidade no SCPI sem entrega identificada no Central: 1 UN (item 1)" in plano
    # O serviço por valor não tem diferença por quantidade.
    assert "item 2" not in plano


def test_a_entrega_de_um_servico_acima_do_ja_entrou_e_um_aviso_no_cartao_do_scpi(client, logado):
    pedido = _misto()
    entrada_fora(pedido, 3500, [(SERVICO_1, "UN", "3")], nf="77")
    plano = _plano(_secao(_abrir(client, pedido), CARTAO_SCPI))
    assert 'passam do "Já entrou" da posição' in plano
    assert "item 4: mais 2 UN" in plano


def test_a_diferenca_por_codigo_de_um_servico_aparece_no_cartao_do_scpi(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": SERVICO_1, "quantidade": "1", "ja_entrou": "1"},
            {"item": 2, "codigo": SERVICO_1, "quantidade": "1", "ja_entrou": "1"},
        ]
    )
    entrada_fora(pedido, 3500, [(SERVICO_1, "UN", "1")], nf="77")
    plano = _plano(_secao(_abrir(client, pedido), CARTAO_SCPI))
    assert (
        f"No total do código {SERVICO_1} (itens 1 e 2): 1 UN no SCPI sem entrega identificada."
        in plano
    )


def test_o_reservado_dos_materiais_nao_esconde_o_servico_reservado_por_recebimento_antigo(
    client, logado
):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100", "ja_entrou": "30"},
            {"item": 2, "codigo": SERVICO_1, "quantidade": "5"},
        ]
    )
    recebimento_antigo(pedido, logado, {2: "1"})  # só o serviço, preparado antes da regra
    reservado = _balanco(_abrir(client, pedido))["Reservado"]
    assert _comeca_com(reservado, "0")  # o serviço não soma no número dos materiais
    assert "RC-" in reservado and "e 1 serviço reservado" in reservado


def test_dois_servicos_reservados_pedem_o_plural_e_o_material_reservado_segue_a_parte(
    client, logado
):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "100"},
            {"item": 2, "codigo": B, "quantidade": "20"},
            {"item": 3, "codigo": SERVICO_1, "quantidade": "5"},
            {"item": 4, "codigo": SERVICO_2, "quantidade": "5"},
        ]
    )
    preparar(pedido, logado, {1: "10"}, nf="801")
    recebimento_antigo(pedido, logado, {3: "1", 4: "1"}, nf="802")
    reservado = _balanco(_abrir(client, pedido))["Reservado"]
    assert reservado.startswith("1 de 2 itens") and "e 2 serviços reservados" in reservado


def test_o_pedido_so_de_servicos_com_servico_reservado_mostra_o_reservado_no_central(
    client, logado
):
    pedido = importar_pedido([{"item": 1, "codigo": SERVICO_1, "quantidade": "5"}])
    plano = _plano(_abrir(client, pedido))
    assert "No Central" not in plano  # sem reserva, o grupo continua ausente
    recebimento_antigo(pedido, logado, {1: "1"})
    texto = _abrir(client, pedido)
    reservado = _balanco(texto, ("Reservado",), marca="No Central")["Reservado"]
    assert _comeca_com(reservado, "1") and "serviço" in reservado and "RC-" in reservado


def test_o_pedido_so_de_servicos_diz_que_o_central_so_tem_a_reserva_quando_ha_o_grupo(
    client, logado
):
    pedido = importar_pedido([{"item": 1, "codigo": SERVICO_1, "quantidade": "5"}])
    plano = _plano(_abrir(client, pedido))
    assert "Os números abaixo são os do SCPI." in plano and "no Central, só a reserva" not in plano
    recebimento_antigo(pedido, logado, {1: "1"})
    plano = _plano(_abrir(client, pedido))
    assert "Os números abaixo são os do SCPI; no Central, só a reserva de um recebimento" in plano
    assert "Os números abaixo são os do SCPI." not in plano


def test_o_concluido_so_de_servicos_nao_tem_a_ressalva_de_itens_por_valor(
    client, logado, modo_completo
):
    pedido = importar_pedido(
        [{"item": 1, "codigo": SERVICO_1, "quantidade": "1", "ja_entrou": "1"}]
    )
    plano = _plano(_abrir(client, pedido))
    assert CONCLUIDO_SCPI in plano  # a conclusão vem antes do aviso de só serviços
    assert RESSALVA_VALOR not in plano and RESSALVA_ANULADO not in plano
