"""A página do pedido de compra com o histórico (spec 016, US2): estoque pelo de/para, entregas,
diferenças e o pedido em qualquer situação e exercício."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Material, ParDePara
from compras import consultas, servicos
from compras.models import PedidoCompra
from pedidos.regras import norm_u
from tests.compras_cenario import (
    ANO,
    entrada_fora,
    importar_pedido,
    item_do_pedido,
    lancar,
    pedido_padrao,
    preparar,
    tirar_da_importacao,
    usuario_recebedor,
)

pytestmark = pytest.mark.django_db

ANTIGO, NOVO = "006.011.020", "006.011.021"


@pytest.fixture
def logado(client):
    usuario = usuario_recebedor()
    client.force_login(usuario)
    return usuario


def _pagina(client, pedido):
    return client.get(reverse("compras:pedido", args=[pedido.pk]))


# --- Estoque pelo de/para (T024) ----------------------------------------------------------------


def _estoque(codigo):
    return consultas.estoque_dos_itens([codigo])[norm_u(codigo)]


def test_canonico_visivel_com_posicao_mostra_o_saldo_mesmo_com_o_original_oculto():
    agora = timezone.now()
    Material.objects.create(codigo=ANTIGO, nome="ANTIGO", unidade="UN", oculto=True)
    Material.objects.create(
        codigo=NOVO, nome="NOVO", unidade="CX", estoque=Decimal("12"), estoque_em=agora
    )
    ParDePara.objects.create(antigo=ANTIGO, novo=NOVO, fator=1)
    estoque = _estoque(ANTIGO)
    assert estoque.consultado == NOVO and estoque.quantidade == Decimal("12")
    assert estoque.unidade == "CX" and estoque.em == agora


@pytest.mark.parametrize(
    ("canonico", "esperado"),
    [
        ({"oculto": True, "estoque_em": "agora"}, None),  # canônico oculto
        ({"estoque_em": None}, None),  # sem posição
        (None, None),  # canônico fora do cadastro
    ],
)
def test_canonico_oculto_ausente_ou_sem_posicao_e_estoque_indisponivel(canonico, esperado):
    Material.objects.create(
        codigo=ANTIGO, nome="ANTIGO", estoque=Decimal("5"), estoque_em=timezone.now()
    )
    if canonico is not None:
        dados = {**canonico}
        if dados.get("estoque_em") == "agora":
            dados["estoque_em"] = timezone.now()
        Material.objects.create(codigo=NOVO, nome="NOVO", estoque=Decimal("9"), **dados)
    ParDePara.objects.create(antigo=ANTIGO, novo=NOVO, fator=1)
    assert _estoque(ANTIGO).quantidade is esperado
    assert not _estoque(ANTIGO).disponivel


def test_sem_par_vale_o_proprio_codigo_e_zero_com_posicao_e_zero():
    Material.objects.create(
        codigo=ANTIGO, nome="X", unidade="UN", estoque=Decimal("0"), estoque_em=timezone.now()
    )
    estoque = _estoque(ANTIGO)
    assert estoque.consultado == ANTIGO and estoque.quantidade == Decimal("0")
    assert estoque.disponivel


def test_pagina_mostra_o_estoque_pelo_canonico(client, logado):
    pedido = pedido_padrao()
    Material.objects.create(
        codigo=NOVO, nome="NOVO", unidade="UN", estoque=Decimal("12"), estoque_em=timezone.now()
    )
    ParDePara.objects.create(antigo=ANTIGO, novo=NOVO, fator=1)
    texto = _pagina(client, pedido).text
    # A nota do código consultado é o `data-dica` da célula Estoque e o texto do leitor de tela.
    assert f'data-dica="estoque pelo código {NOVO}"' in texto
    assert f'estoque pelo código <span class="mono">{NOVO}</span></span>' in texto
    assert "Estoque indisponível" in texto  # o 023.003.004 não tem posição


# --- Página (T025) ------------------------------------------------------------------------------


def test_abre_concluido_e_de_exercicio_anterior_sem_receber(client, logado):
    pedido = importar_pedido(
        [{"item": 1, "codigo": "031.001.001", "quantidade": "10"}],
        numped=f"00600/{ANO % 100:02d}",
    )
    lancar(preparar(pedido, logado, {1: "10"}, nf="9001"))
    tirar_da_importacao(pedido)
    resposta = _pagina(client, pedido)
    assert resposta.status_code == 200
    texto = resposta.text
    assert "Conclusão deduzida" in texto and "deduzida pelos recebimentos" in texto
    assert "Ausente do relatório desde" in texto
    assert "Receber total" not in texto
    PedidoCompra.objects.filter(pk=pedido.pk).update(exercicio=ANO - 1)
    texto = _pagina(client, pedido).text
    assert "Outro exercício" in texto and "Receber total" not in texto


def test_item_ausente_mostra_a_ultima_posicao(client, logado):
    pedido = pedido_padrao()
    item = item_do_pedido(pedido, 2)
    item.ausente_desde = pedido.atualizado_por
    item.save()
    texto = _pagina(client, pedido).text
    assert "Item ausente do relatório" in texto and "os números são os da última posição" in texto


def test_item_ausente_mostra_a_data_da_posicao_dos_seus_numeros(client, logado):
    from catalogo.models import Importacao

    pedido = pedido_padrao()
    posicao = pedido.atualizado_por
    sumico = Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        inicio=posicao.inicio + timedelta(days=1),
    )
    item = item_do_pedido(pedido, 2)
    item.ausente_desde = sumico
    item.save()
    resposta = _pagina(client, pedido)
    itens = {d["item"].item: d for d in resposta.context["itens"]}
    assert itens[2]["posicao_em"] == posicao.inicio  # a dos números, não a do sumiço
    assert itens[1]["posicao_em"] == sumico.inicio  # presente: a última importação
    data = timezone.localtime(posicao.inicio).strftime("%d/%m/%Y")
    assert f"os números são os da última posição, de {data}" in resposta.text


def test_item_ausente_sem_exercicio_na_posicao_anterior_fica_sem_data(client, logado):
    from catalogo.models import Importacao

    pedido = pedido_padrao()
    posicao = pedido.atualizado_por
    # Uma importação de antes do registro do exercício, depois da do pedido: pode ser de outro ano.
    Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        inicio=posicao.inicio + timedelta(days=1),
        exercicio=None,
    )
    sumico = Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        inicio=posicao.inicio + timedelta(days=2),
        exercicio=posicao.exercicio,
    )
    item = item_do_pedido(pedido, 2)
    item.ausente_desde = sumico
    item.save()
    itens = {d["item"].item: d for d in _pagina(client, pedido).context["itens"]}
    assert itens[2]["posicao_em"] is None


def test_item_por_valor_aparece_com_os_valores_do_scpi(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": ANTIGO, "quantidade": "10"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "300", "controle": "T"},
        ]
    )
    texto = _pagina(client, pedido).text
    assert "Controle por valor" in texto and "300" in texto


def test_entregas_recebido_e_diferencas(client, logado):
    hoje = timezone.localdate()
    # O pedido dois dias antes de hoje: em 1º e 2 de janeiro, a data padrão (1º de janeiro) ficaria
    # depois da primeira entrega.
    pedido = pedido_padrao(data=hoje - timedelta(days=2))  # item 1: 100, 50 já entraram; item 2: 20
    r1 = lancar(preparar(pedido, logado, {1: "10"}, nf="501", data=hoje - timedelta(days=2)))
    r2 = lancar(preparar(pedido, logado, {1: "5", 2: "4"}, nf="502", data=hoje - timedelta(days=1)))
    cancelado = preparar(pedido, logado, {2: "1"}, nf="503")
    servicos.cancelar_recebimento(cancelado.pk, logado, motivo="errado")
    entrada_fora(pedido, 3700, [("023.003.004", "UN", "2")], nf="", data=hoje)
    resposta = _pagina(client, pedido)
    texto = resposta.text
    entregas = resposta.context["entregas"]
    assert [e.rotulo for e in entregas] == [f"003700/{ANO % 100:02d}", r2.rotulo, r1.rotulo]
    assert "Sem NF" in texto and "Fora do Central" in texto
    assert cancelado.rotulo not in [e.rotulo for e in entregas]  # o cancelado não é entrega
    itens = {d["item"].item: d for d in resposta.context["itens"]}
    assert itens[1]["resumo"].recebido_central == Decimal("15")
    assert itens[2]["resumo"].recebido_central == Decimal("4")  # a de fora não soma aqui
    assert itens[2]["resumo"].ultima_entrada == hoje
    # Item 1: 50 no SCPI, 15 identificados → 35 sem entrega identificada.
    assert "Quantidade no SCPI sem entrega identificada no Central: 35 UN (item 1)" in texto
    # Item 2: 0 no SCPI, 6 identificados → passam do "Já entrou".
    assert "As entregas identificadas passam do" in texto and "(item 2: mais 6 UN)" in texto


def test_entrada_de_fora_com_codigo_repetido_nao_e_atribuida(client, logado):
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": ANTIGO, "quantidade": "10", "ja_entrou": "3"},
            {"item": 3, "codigo": ANTIGO, "quantidade": "10"},
        ]
    )
    entrada_fora(pedido, 3800, [(ANTIGO, "UN", "2")], nf="88")
    texto = _pagina(client, pedido).text
    assert "Item do pedido não identificado (itens 1 e 3)" in texto
    assert "Quantidade no SCPI sem entrega identificada no Central" not in texto
    assert "No total do código" in texto and "1 UN no SCPI sem entrega identificada" in texto


def test_sem_entrega_diz_que_nao_ha(client, logado):
    texto = _pagina(client, importar_pedido([{"item": 1, "codigo": ANTIGO}])).text
    assert "Nenhuma entrega identificada no Central." in texto
