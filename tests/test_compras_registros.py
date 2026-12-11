"""Os registros da linha do tempo (spec 016, US3, PR 2): o que a importação grava, a classificação
e as alterações de recebimento."""

import uuid
from decimal import Decimal

import pytest
from django.utils import timezone

from compras import importacao, servicos
from compras.models import (
    AlteracaoRecebimento,
    ClassificacaoPedido,
    MudancaItemPedido,
    PedidoCompra,
    TransicaoPedido,
)
from tests.compras_cenario import ANO, importar_pedido, preparar, usuario_recebedor
from tests.relacao_pedidos_compra import ItemPedidoCSV, csv_pedidos

pytestmark = pytest.mark.django_db

NUMPED = f"00514/{ANO % 100:02d}"
OUTRO = f"00515/{ANO % 100:02d}"


def _csv(numped=NUMPED, item=1, codigo="006.011.020", **campos):
    return ItemPedidoCSV(numped, item, codigo, data=timezone.localdate().replace(day=1), **campos)


def _importar(itens, **opcoes):
    return importacao.importar(lambda: csv_pedidos(itens), **opcoes)


def _mudancas(**filtro):
    return sorted(
        MudancaItemPedido.objects.filter(**filtro).values_list(
            "item__item", "campo", "antes", "depois"
        )
    )


def _pedido(numped=NUMPED):
    return PedidoCompra.objects.get(exercicio=ANO, numero=int(numped[:5]))


# --- Importação (T030) --------------------------------------------------------------------------


def test_a_primeira_importacao_grava_a_posicao_inicial_e_o_criado_por():
    imp = _importar([_csv(quantidade="100", ja_entrou="40")])
    assert imp.situacao == "SUCESSO", imp.erro
    assert _pedido().criado_por == imp
    assert _mudancas(importacao=imp) == sorted(
        [
            (1, "quantidade", None, Decimal("100")),
            (1, "anulado", None, Decimal("0")),
            (1, "subpedido", None, Decimal("0")),
            (1, "ja_entrou", None, Decimal("40")),
            (1, "saldo", None, Decimal("60")),
        ]
    )
    assert not TransicaoPedido.objects.exists()


def test_a_mesma_importacao_de_novo_nao_grava_nada():
    _importar([_csv(quantidade="100", ja_entrou="40")])
    antes = (MudancaItemPedido.objects.count(), TransicaoPedido.objects.count())
    segunda = _importar([_csv(quantidade="100", ja_entrou="40")])
    assert segunda.situacao == "SUCESSO"
    assert (MudancaItemPedido.objects.count(), TransicaoPedido.objects.count()) == antes
    assert _pedido().criado_por != segunda


def test_cada_campo_que_muda_vira_um_registro_com_antes_e_depois():
    _importar([_csv(quantidade="100", ja_entrou="40")])
    segunda = _importar([_csv(quantidade="100", ja_entrou="100")])
    assert _mudancas(importacao=segunda) == [
        (1, "ja_entrou", Decimal("40"), Decimal("100")),
        (1, "saldo", Decimal("60"), Decimal("0")),
    ]


def test_item_novo_de_pedido_conhecido_ganha_a_posicao_inicial():
    _importar([_csv()])
    segunda = _importar([_csv(), _csv(item=2, codigo="023.003.004", quantidade="5")])
    assert {r[0] for r in _mudancas(importacao=segunda)} == {2}


def test_saida_e_volta_do_pedido_e_do_item():
    _importar([_csv(), _csv(item=2, codigo="023.003.004"), _csv(OUTRO, 1, "008.001.002")])
    # O item 2 some com o pedido presente; o outro pedido some inteiro.
    sumiu = _importar([_csv()])
    tipos = sorted(
        TransicaoPedido.objects.filter(importacao=sumiu).values_list(
            "pedido__numero", "tipo", "item__item"
        )
    )
    assert tipos == [(514, "ITEM_AUSENTE", 2), (515, "SAIU", None)]
    voltou = _importar([_csv(), _csv(item=2, codigo="023.003.004"), _csv(OUTRO, 1, "008.001.002")])
    tipos = sorted(
        TransicaoPedido.objects.filter(importacao=voltou).values_list(
            "pedido__numero", "tipo", "item__item"
        )
    )
    assert tipos == [(514, "ITEM_VOLTOU", 2), (515, "VOLTOU", None)]


def test_importacao_recusada_nao_grava_nenhum_registro():
    itens = [_csv(item=i, codigo=f"006.011.{i:03d}") for i in range(1, 16)]
    _importar(itens)
    contagem = (
        MudancaItemPedido.objects.count(),
        TransicaoPedido.objects.count(),
        ClassificacaoPedido.objects.count(),
    )
    cortada = _importar(itens[:2])  # 13 de 15 somem: o corte de 20%
    assert cortada.situacao == "FALHA"
    ilegivel = importacao.importar(lambda: b"lixo;sem;cabecalho\n")
    assert ilegivel.situacao == "FALHA"
    assert (
        MudancaItemPedido.objects.count(),
        TransicaoPedido.objects.count(),
        ClassificacaoPedido.objects.count(),
    ) == contagem


# --- Classificação (T031) -----------------------------------------------------------------------


def _classificacoes(pedido):
    return list(
        ClassificacaoPedido.objects.filter(pedido=pedido)
        .order_by("id")
        .values_list("tipo", "anterior", "situacao")
    )


def test_inicial_na_primeira_importacao_e_no_pedido_novo_de_importacao_posterior():
    _importar([_csv()])
    assert _classificacoes(_pedido()) == [("INICIAL", "", "com_saldo")]
    _importar([_csv(), _csv(OUTRO, 1, "008.001.002")])
    assert _classificacoes(_pedido()) == [("INICIAL", "", "com_saldo")]  # nada mudou
    assert _classificacoes(_pedido(OUTRO)) == [("INICIAL", "", "com_saldo")]


def _pedido_recebido_e_lancado(usuario):
    """O pedido de 10 e 5 com um recebimento de tudo lançado pelo robô."""
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "10"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "5"},
        ]
    )
    r = preparar(pedido, usuario, {1: "10", 2: "5"})
    resposta = servicos.ligar_a_mao(r.pk, "003600/26", timezone.now())
    assert resposta.ok
    return pedido, r


def test_conclusao_deduzida_quando_o_pedido_sai_e_com_saldo_quando_volta():
    usuario = usuario_recebedor()
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "10"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "5"},
        ]
    )
    r = preparar(pedido, usuario, {1: "10", 2: "5"})
    from tests.compras_cenario import lancar

    lancar(r)
    _importar([_csv(OUTRO, 1, "008.001.002")])  # o pedido sai do relatório
    assert _classificacoes(pedido)[-1] == ("MUDOU", "com_saldo", "concluido_deduzido")
    _importar(
        [
            _csv(OUTRO, 1, "008.001.002"),
            ItemPedidoCSV(NUMPED, 1, "006.011.020", quantidade="10", data=pedido.data),
            ItemPedidoCSV(NUMPED, 2, "023.003.004", quantidade="5", data=pedido.data),
        ]
    )
    assert _classificacoes(pedido)[-1] == ("MUDOU", "concluido_deduzido", "com_saldo")


def test_ligar_a_mao_num_pedido_ausente_reclassifica_na_hora_com_o_recebimento():
    usuario = usuario_recebedor()
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "10"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "5"},
        ]
    )
    r = preparar(pedido, usuario, {1: "10", 2: "5"})
    _importar([_csv(OUTRO, 1, "008.001.002")])  # sai com o recebimento aberto: não confirmada
    assert _classificacoes(pedido)[-1] == ("MUDOU", "com_saldo", "nao_confirmada")
    assert servicos.ligar_a_mao(r.pk, "003600/26", timezone.now()).ok
    ultima = ClassificacaoPedido.objects.filter(pedido=pedido).latest("id")
    assert (ultima.tipo, ultima.anterior, ultima.situacao) == (
        "MUDOU",
        "nao_confirmada",
        "concluido_deduzido",
    )
    assert (ultima.recebimento_id, ultima.importacao_id, ultima.origem) == (r.pk, None, "deduzida")


def test_pedido_legado_sem_classificacao_ganha_a_inicial_de_antes_e_a_de_depois():
    usuario = usuario_recebedor()
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "10"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "5"},
        ]
    )
    r = preparar(pedido, usuario, {1: "10", 2: "5"})
    _importar([_csv(OUTRO, 1, "008.001.002")])
    ClassificacaoPedido.objects.filter(pedido=pedido).delete()  # como um pedido de antes
    assert servicos.ligar_a_mao(r.pk, "003600/26", timezone.now()).ok
    assert _classificacoes(pedido) == [
        ("INICIAL", "", "nao_confirmada"),
        ("MUDOU", "nao_confirmada", "concluido_deduzido"),
    ]
    assert set(
        ClassificacaoPedido.objects.filter(pedido=pedido).values_list("recebimento", flat=True)
    ) == {r.pk}


def test_servico_no_pedido_presente_nao_grava_classificacao():
    usuario = usuario_recebedor()
    pedido = importar_pedido([{"item": 1, "codigo": "006.011.020", "quantidade": "10"}])
    r = preparar(pedido, usuario, {1: "4"})
    antes = _classificacoes(pedido)
    assert servicos.cancelar_recebimento(r.pk, usuario, motivo="NF errada").ok
    assert _classificacoes(pedido) == antes


# --- Alterações de recebimento (T032) ----------------------------------------------------------


def _editar(r, usuario, versao, quantidade):
    item = r.pedido.itens.get(item=1)
    return servicos.editar_recebimento(
        r.pk,
        usuario,
        versao=versao,
        nf=r.nf,
        data_recebimento=r.data_recebimento,
        itens={item.pk: quantidade},
    )


def test_duas_edicoes_e_o_cancelamento_gravam_uma_alteracao_cada_e_o_reenvio_nao_duplica():
    usuario = usuario_recebedor()
    pedido = importar_pedido([{"item": 1, "codigo": "006.011.020", "quantidade": "10"}])
    r = preparar(pedido, usuario, {1: "4"})
    assert _editar(r, usuario, 1, "5").ok
    assert _editar(r, usuario, 2, "6").ok
    reenvio = _editar(r, usuario, 2, "6")
    assert reenvio.ok and reenvio.reenvio
    assert servicos.cancelar_recebimento(r.pk, usuario, motivo="NF devolvida").ok
    assert list(
        AlteracaoRecebimento.objects.filter(recebimento=r)
        .order_by("id")
        .values_list("tipo", "versao", "autor", "legado", "motivo")
    ) == [
        ("ALTERADO", 2, usuario.pk, False, ""),
        ("ALTERADO", 3, usuario.pk, False, ""),
        ("CANCELADO", 4, usuario.pk, False, "NF devolvida"),
    ]


def test_o_robo_de_entradas_nao_grava_classificacao(journal):  # noqa: ARG001
    from pedidos.models import ExecucaoRobo
    from scpi.lancamento_entradas import executar_lancamento_entradas
    from tests.scpi_entradas_simulado import SCPIEntradasSimulado

    usuario = usuario_recebedor()
    pedido = importar_pedido([{"item": 1, "codigo": "006.011.020", "quantidade": "10"}])
    scpi = SCPIEntradasSimulado()
    scpi.pedido(pedido.ano, pedido.numero, {1: ("006.011.020", "10")})
    r = preparar(pedido, usuario, {1: "10"})
    antes = ClassificacaoPedido.objects.count()
    execucao = ExecucaoRobo.objects.create(robo="ENTRADAS")
    executar_lancamento_entradas(
        execucao, scpi.abrir, recebimentos=[r.rotulo], extrair=scpi.relatorio_entradas
    )
    r.refresh_from_db()
    assert r.status == "LANCADO"
    assert ClassificacaoPedido.objects.count() == antes


def test_envio_igual_de_preparo_nao_grava_alteracao():
    usuario = usuario_recebedor()
    pedido = importar_pedido([{"item": 1, "codigo": "006.011.020", "quantidade": "10"}])
    envio = uuid.uuid4()
    preparar(pedido, usuario, {1: "4"}, envio=envio)
    assert not AlteracaoRecebimento.objects.exists()


def test_no_modo_completo_a_deduzida_vira_confirmada_ou_revista():
    from compras import classificacao
    from compras import situacao as regra

    anterior = ClassificacaoPedido(situacao=regra.CONCLUIDO_DEDUZIDO)
    concluido = regra.Situacao(regra.CONCLUIDO, regra.ORIGEM_SCPI)
    subpedido = regra.Situacao(regra.SUBPEDIDO, regra.ORIGEM_SCPI)
    assert classificacao._tipo(anterior, concluido, regra.COMPLETO) == "CONFIRMADA"
    assert classificacao._tipo(anterior, subpedido, regra.COMPLETO) == "REVISTA"
    assert classificacao._tipo(anterior, concluido, regra.FILTRADO) == "MUDOU"
    assert classificacao._tipo(None, concluido, regra.FILTRADO) == "INICIAL"
