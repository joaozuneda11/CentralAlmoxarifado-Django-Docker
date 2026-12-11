"""As entregas de um pedido (spec 016, US2, `compras/entregas.py`). Puro, sem banco."""

from datetime import date
from decimal import Decimal

from compras import entregas as e

D = Decimal


def item(n, codigo, *, unidade="UN", entrou="0", controle="Q"):
    return e.ItemEntrega(n, n, codigo, unidade, controle, D(entrou))


def rec(pk, dia, *linhas, nf="501"):
    return e.RecebimentoEntrega(pk, f"RC-{pk:04d}", dia, nf, tuple((i, D(q)) for i, q in linhas))


def ext(numero, dia, *linhas, nf="900"):
    return e.ExternaEntrega(
        f"{numero:06d}/26", (2026, numero), dia, nf, tuple((c, u, D(q)) for c, u, q in linhas)
    )


A, B = "006.011.020", "023.003.004"


def test_soma_do_central_e_ultima_entrada_por_item():
    m = e.montar(
        [item(1, A, entrou="15"), item(2, B)],
        [rec(1, date(2026, 3, 1), (1, "10")), rec(2, date(2026, 4, 2), (1, "5"))],
        [],
    )
    assert m.resumo[1].recebido_central == D(15)
    assert m.resumo[1].ultima_entrada == date(2026, 4, 2)
    assert m.resumo[1].diferenca_scpi == D(0)
    assert m.resumo[2].recebido_central == D(0)
    assert m.resumo[2].ultima_entrada is None


def test_externa_atribuivel_entra_no_item_e_na_diferenca_mas_nao_no_recebido():
    m = e.montar(
        [item(1, A, entrou="30")],
        [rec(1, date(2026, 3, 1), (1, "10"))],
        [ext(7, date(2026, 3, 5), (A, "UN", "15"))],
    )
    assert m.resumo[1].recebido_central == D(10)
    assert m.resumo[1].ultima_entrada == date(2026, 3, 5)
    assert m.resumo[1].diferenca_scpi == D(5)  # 30 no SCPI, 25 identificados
    linha = m.entregas[0].linhas[0]
    assert linha.item_numero == 1 and not linha.nao_identificado


def test_externa_ambigua_lista_candidatos_e_nao_muda_a_ultima_entrada():
    m = e.montar(
        [item(1, A, entrou="10"), item(3, A, entrou="10")],
        [rec(1, date(2026, 3, 1), (1, "10"))],
        [ext(8, date(2026, 5, 1), (A, "UN", "8"))],
    )
    fora = next(x for x in m.entregas if not x.do_central)
    assert fora.linhas[0].nao_identificado
    assert fora.linhas[0].candidatos == (1, 3)
    assert m.resumo[1].ultima_entrada == date(2026, 3, 1)
    assert m.resumo[3].ultima_entrada is None
    # Sem diferença individual: só no total do código (20 − 10 − 8).
    assert m.resumo[1].diferenca_scpi is None and m.resumo[3].diferenca_scpi is None
    assert [(d.codigo, d.itens, d.diferenca) for d in m.diferencas_codigo] == [(A, (1, 3), D(2))]


def test_ambigua_com_unidades_diferentes_ou_desconhecidas_nao_da_diferenca():
    itens_unidades_diferentes = [item(1, A, unidade="UN"), item(2, A, unidade="CX")]
    m = e.montar(itens_unidades_diferentes, [], [ext(9, date(2026, 5, 1), (A, "UN", "1"))])
    assert m.diferencas_codigo == []
    itens_iguais = [item(1, A), item(2, A)]
    for unidade in ("", "CX"):
        m = e.montar(itens_iguais, [], [ext(9, date(2026, 5, 1), (A, unidade, "1"))])
        assert m.diferencas_codigo == [], unidade


def test_entregas_acima_do_ja_entrou_ficam_negativas():
    m = e.montar([item(1, A, entrou="100")], [rec(1, date(2026, 3, 1), (1, "110"))], [])
    assert m.resumo[1].diferenca_scpi == D(-10)


def test_item_por_valor_nao_tem_diferenca():
    m = e.montar([item(1, A, controle="T", entrou="5")], [], [])
    assert m.resumo[1].diferenca_scpi is None


def test_ordem_data_decrescente_central_antes_de_fora_no_mesmo_dia():
    dia = date(2026, 4, 1)
    m = e.montar(
        [item(1, A), item(2, B)],
        [rec(1, dia, (1, "1")), rec(2, dia, (2, "1")), rec(3, date(2026, 3, 1), (1, "1"))],
        [ext(5, dia, (A, "UN", "1")), ext(6, date(2026, 5, 1), (B, "UN", "1"), nf="")],
    )
    assert [x.rotulo for x in m.entregas] == ["000006/26", "RC-0002", "RC-0001", "000005/26",
                                              "RC-0003"]  # fmt: skip
    assert m.entregas[0].nf is None  # "Sem NF"


def test_codigo_fora_do_pedido_fica_sem_item_e_sem_candidatos():
    m = e.montar([item(1, A)], [], [ext(5, date(2026, 4, 1), ("999.999.999", "UN", "1"))])
    linha = m.entregas[0].linhas[0]
    assert linha.nao_identificado and linha.candidatos == ()
    assert m.diferencas_codigo == []


def test_externa_em_outra_unidade_e_atribuida_sem_diferenca():
    # 20 UN no SCPI e uma entrada de fora de 2 CX: sem conversão, nenhuma diferença se calcula.
    m = e.montar([item(1, A, entrou="20")], [], [ext(7, date(2026, 3, 5), (A, "CX", "2"))])
    assert m.entregas[0].linhas[0].item_numero == 1
    assert m.resumo[1].ultima_entrada == date(2026, 3, 5)
    assert m.resumo[1].diferenca_scpi is None


def test_externa_sem_unidade_tambem_fica_sem_diferenca():
    m = e.montar([item(1, A, entrou="20")], [], [ext(7, date(2026, 3, 5), (A, "", "2"))])
    assert m.resumo[1].diferenca_scpi is None
