"""A situação do pedido (spec 016, `compras/situacao.py`): tabelas do modo filtrado (P2) e da
matriz do modo completo (P1). Puro, sem banco."""

from datetime import datetime
from decimal import Decimal

import pytest

from compras import situacao as s

D = Decimal
POSICAO = datetime(2026, 5, 4, 7, 15)


def item(n=1, *, controle="Q", qtd="10", anu="0", sub="0", entrou="0", saldo=None, presente=True,
         recebido="0"):  # fmt: skip
    saldo_calc = D(qtd) - D(anu) - D(entrou) - D(sub) if saldo is None else D(saldo)
    return s.FotoItem(
        id=n,
        numero=n,
        codigo=f"006.011.{n:03d}",
        unidade="UN",
        controle=controle,
        quantidade=D(qtd),
        anulado=D(anu),
        subpedido=D(sub),
        ja_entrou=D(entrou),
        saldo_scpi=saldo_calc,
        presente=presente,
        recebido_central=D(recebido),
    )


def foto(*itens, presente=True, aberto=False, modo=s.FILTRADO, exercicio=2026, **kw):
    return s.FotoPedido(
        exercicio=exercicio,
        exercicio_atual=2026,
        presente=presente,
        itens=tuple(itens),
        tem_recebimento_aberto=aberto,
        modo=modo,
        posicao_em=POSICAO,
        **kw,
    )


# --- Modo filtrado (P2) ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pedido", "esperado"),
    [
        # Ausente, só Q, sem aberto, sem subpedido, soma por item = QTD − QTDANU, entrega positiva.
        (
            foto(item(1, recebido="10"), item(2, qtd="5", anu="2", recebido="3"), presente=False),
            s.CONCLUIDO_DEDUZIDO,
        ),
        # Entrega parcial com o restante anulado também deduz.
        (foto(item(1, qtd="10", anu="4", recebido="6"), presente=False), s.CONCLUIDO_DEDUZIDO),
        # Presente com saldo: Com saldo (os subestados ficam com a spec 014).
        (foto(item(1, saldo="10")), s.COM_SALDO),
        # Excesso: recebido mais que QTD − QTDANU.
        (foto(item(1, recebido="11"), presente=False), s.NAO_CONFIRMADA),
        # Falta: recebido menos (o "Já entrou" não conta).
        (foto(item(1, entrou="10", recebido="4"), presente=False), s.NAO_CONFIRMADA),
        # Um item sem recebimento algum.
        (foto(item(1, recebido="10"), item(2, recebido="0"), presente=False), s.NAO_CONFIRMADA),
        # Item T (pedido só T ou misto) não deduz.
        (foto(item(1, recebido="10"), item(2, controle="T"), presente=False), s.NAO_CONFIRMADA),
        (foto(item(1, controle="T"), presente=False), s.NAO_CONFIRMADA),
        # Subpedido em qualquer item impede.
        (foto(item(1, sub="2", recebido="10"), presente=False), s.NAO_CONFIRMADA),
        # Recebimento aberto impede.
        (foto(item(1, recebido="10"), presente=False, aberto=True), s.NAO_CONFIRMADA),
        # Sem nenhuma entrega positiva (tudo anulado): não deduz.
        (foto(item(1, qtd="10", anu="10"), presente=False), s.NAO_CONFIRMADA),
        # Sem item nenhum: dados insuficientes.
        (foto(presente=False), s.NAO_CONFIRMADA),
        # Presente sem saldo em Q (zerado ou ausente) não é encerramento provado.
        (foto(item(1, entrou="10")), s.NAO_CONFIRMADA),
        (foto(item(1, saldo="5", presente=False), item(2, entrou="10")), s.NAO_CONFIRMADA),
        # Presente só com itens por valor.
        (foto(item(1, controle="T")), s.CONTROLE_VALOR_SITUACAO),
    ],
)
def test_situacao_filtrada(pedido, esperado):
    assert s.situacao_filtrada(pedido).codigo == esperado


def test_conclusao_deduzida_traz_a_origem_deduzida():
    sit = s.situacao(foto(item(1, recebido="10"), presente=False))
    assert sit.codigo == s.CONCLUIDO_DEDUZIDO
    assert sit.deduzida
    assert sit.origem_texto == "deduzida pelos recebimentos"
    assert sit.rotulo == "Conclusão deduzida"
    assert s.no_filtro(sit, "concluidos")


def test_nao_confirmada_vem_com_a_posicao_do_scpi_e_cai_em_outras():
    sit = s.situacao(foto(item(1, recebido="4"), presente=False))
    assert sit.origem_texto == "posição do SCPI de 04/05/2026"
    assert s.no_filtro(sit, "outras")
    assert not s.no_filtro(sit, "concluidos")


def test_indicacoes_outro_exercicio_e_item_ausente():
    sit = s.situacao(foto(item(1, saldo="5"), item(2, presente=False), exercicio=2025))
    assert sit.de_outro_exercicio
    assert sit.item_ausente == (2,)


# --- Modo completo (P1) ------------------------------------------------------------------------


def completo(*itens, **kw):
    return foto(*itens, modo=s.COMPLETO, **kw)


@pytest.mark.parametrize(
    ("pedido", "esperado"),
    [
        # 1. Excluído (prova de exclusão) vence tudo, até o saldo.
        (completo(item(1, saldo="5"), presente=False, ausente_em_completa=True), s.EXCLUIDO),
        # 2. Com saldo.
        (completo(item(1, saldo="5")), s.COM_SALDO),
        # 3. Sem saldo em Q, com item que sumiu.
        (
            completo(item(1, entrou="10"), item(2, entrou="1", qtd="1", presente=False)),
            s.NAO_CONFIRMADA,
        ),
        # 4. Só T.
        (completo(item(1, controle="T"), item(2, controle="T")), s.CONTROLE_VALOR_SITUACAO),
        # 5. Subpedido, integral ou parcial, mesmo com entrega ou anulação noutra parte.
        (completo(item(1, sub="10")), s.SUBPEDIDO),
        (completo(item(1, sub="4", entrou="3", anu="3")), s.SUBPEDIDO),
        # 6. Concluído, inclusive parcial com o restante anulado.
        (completo(item(1, entrou="10")), s.CONCLUIDO),
        (completo(item(1, entrou="6", anu="4")), s.CONCLUIDO),
        # 7. Anulado: tudo anulado, nada entregue.
        (completo(item(1, anu="10"), item(2, qtd="3", anu="3")), s.ANULADO),
        # 8. Nenhuma prova: zerado sem entrega, sem subpedido e sem anulado que cubra.
        (completo(item(1, saldo="0")), s.NAO_CONFIRMADA),
        # Ausente sem prova de exclusão.
        (completo(item(1, entrou="10"), presente=False), s.NAO_CONFIRMADA),
    ],
)
def test_situacao_completa(pedido, esperado):
    assert s.situacao_completa(pedido).codigo == esperado


def test_misto_aplica_a_matriz_aos_q_e_ganha_o_sufixo():
    sit = s.situacao(completo(item(1, entrou="10"), item(2, controle="T")))
    assert sit.codigo == s.CONCLUIDO
    assert sit.misto
    assert sit.rotulo == "Concluído quanto aos itens por quantidade"


def test_com_saldo_nunca_ganha_o_sufixo_do_misto():
    sit = s.situacao(completo(item(1, saldo="5"), item(2, controle="T")))
    assert sit.rotulo == "Com saldo"


def test_excluido_mostra_a_data_da_deteccao():
    quando = datetime(2026, 6, 1, 7, 15)
    sit = s.situacao(
        completo(item(1), presente=False, ausente_em_completa=True, excluido_em=quando)
    )
    assert sit.origem_texto == "posição do SCPI de 01/06/2026"
    assert s.no_filtro(sit, "anulados")


def test_saldo_negativo_no_completo_nao_encerra():
    # 10 pedidos, 11 já entraram: o SCPI aceita (saldo −1). Não está zerado, P1 não conclui.
    pedido = foto(item(1, entrou="11"), modo=s.COMPLETO)
    assert pedido.itens[0].saldo_scpi == D(-1)
    assert s.situacao(pedido).codigo == s.NAO_CONFIRMADA
