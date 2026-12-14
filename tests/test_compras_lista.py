"""A lista de pedidos de compra com o histórico (spec 016, US1): filtros por situação, exercício,
busca por NF, resultado vazio e Última entrega."""

import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.urls import reverse
from django.utils import timezone

from compras import consultas, servicos
from compras import situacao as s
from compras.models import PedidoCompra, Recebimento, TravaPedido
from compras.views import filtrar
from tests.compras_cenario import (
    ANO,
    entrada_fora,
    importar_pedido,
    item_do_pedido,
    lancar,
    pedido_padrao,
    preparar,
    recebimento_antigo,
    tirar_da_importacao,
    usuario_recebedor,
)

pytestmark = pytest.mark.django_db

URL = reverse("compras:pedidos")
A, B, C = "006.011.020", "023.003.004", "031.001.001"


@pytest.fixture
def logado(client):
    usuario = usuario_recebedor()
    client.force_login(usuario)
    return usuario


def _link(pedido):
    return reverse("compras:pedido", args=[pedido.pk])


def numped(numero: int) -> str:
    return f"{numero:05d}/{ANO % 100:02d}"


def pedido_concluido(usuario, numero=600, codigo=C, fornecedor="19502", nf="9001"):
    """Um pedido de um item de 10, recebido inteiro pelo Central e fora da importação."""
    pedido = importar_pedido(
        [{"item": 1, "codigo": codigo, "quantidade": "10"}],
        numped=numped(numero),
        fornecedor=fornecedor,
    )
    lancar(preparar(pedido, usuario, {1: "10"}, nf=nf))
    return tirar_da_importacao(pedido)


def _listar(client, **params):
    return client.get(URL, params).text


# --- Base: o subestado de Com saldo não muda (T009) ---------------------------------------------


def test_estados_dos_pedidos_continua_igual_para_cada_subestado(logado):
    from decimal import Decimal

    from catalogo.models import Material

    disponivel = pedido_padrao()
    travado = importar_pedido([{"item": 1, "codigo": B, "quantidade": "5"}], numped=numped(701))
    servicos.travar_pedido(travado.pk, TravaPedido.Motivo.TELA, "teste")
    conferir = importar_pedido([{"item": 1, "codigo": C, "quantidade": "5"}], numped=numped(702))
    preparar(conferir, logado, {1: "5"})
    sem_item = importar_pedido(
        [{"item": 1, "codigo": "099.099.099", "quantidade": "5"}], numped=numped(703)
    )
    item = item_do_pedido(conferir, 1)
    item.anulado, item.saldo_scpi = Decimal("3"), Decimal("2")
    item.save()
    Material.objects.filter(codigo="099.099.099").update(oculto=True)
    pedidos = list(PedidoCompra.objects.all())
    assert consultas.estados_dos_pedidos(pedidos) == {
        disponivel.pk: "disponivel",
        travado.pk: "travado",
        conferir.pk: "precisa_conferencia",
        sem_item.pk: "disponivel",  # sem item disponível: a lista padrão é que o deixa de fora
    }
    for pedido in pedidos:
        assert (
            consultas.estado_do_pedido(pedido) == consultas.estados_dos_pedidos([pedido])[pedido.pk]
        )


# --- Filtros (T011–T013) ------------------------------------------------------------------------


def test_filtro_padrao_e_o_de_antes_e_concluido_so_aparece_em_concluidos(client, logado):
    com_saldo = pedido_padrao()
    concluido = pedido_concluido(logado)
    padrao = _listar(client)
    assert _link(com_saldo) in padrao and _link(concluido) not in padrao
    concluidos = _listar(client, filtro="concluidos")
    assert _link(concluido) in concluidos and _link(com_saldo) not in concluidos
    assert "Conclusão deduzida" in concluidos and "deduzida pelos recebimentos" in concluidos
    todos = _listar(client, filtro="todos")
    assert _link(concluido) in todos and _link(com_saldo) in todos


def test_ausente_com_recebimento_aberto_continua_no_padrao(client, logado):
    pedido = pedido_padrao()
    preparar(pedido, logado, {1: "5"})
    tirar_da_importacao(pedido)
    assert _link(pedido) in _listar(client)
    assert _link(pedido) in _listar(client, filtro="aberto")


def test_lista_exclui_apenas_pedidos_exclusivamente_de_servicos(client, logado):
    material = pedido_padrao()
    servico = {"item": 1, "codigo": "800.009.185", "controle": "T", "quantidade": "1"}
    so_servico = importar_pedido([servico], numped=numped(601))
    misto = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "5"},
            {"item": 2, "codigo": "800.004.002", "quantidade": "1"},
        ],
        numped=numped(602),
    )
    preparar(misto, logado, {1: "1"})
    for filtro in ("", "todos", "outras", "aberto"):
        texto = _listar(client, filtro=filtro)
        assert _link(so_servico) not in texto
        if filtro != "outras":
            assert _link(misto) in texto
        if filtro in ("", "todos"):
            assert _link(material) in texto
    for termo in (A, "800.004.002"):
        assert _link(misto) in _listar(client, filtro="todos", exercicio="todos", q=termo)
    assert "Ver em Todos" not in _listar(client, filtro="concluidos", q="601")
    assert "Ver em Todos" in _listar(client, filtro="concluidos", q="602")


def _so_servico(numero):
    return importar_pedido(
        [{"item": 1, "codigo": "800.004.002", "quantidade": "3"}], numped=numped(numero)
    )


def test_so_servicos_sem_pendencia_fica_fora_de_todos_e_dos_outros_filtros(client, logado):
    pedido = _so_servico(603)
    for filtro in ("", "aberto", "travados", "todos"):
        assert _link(pedido) not in _listar(client, filtro=filtro)


def test_so_servicos_com_trava_aberta_aparece_em_travados_e_em_todos(client, logado):
    pedido = _so_servico(603)
    servicos.travar_pedido(pedido.pk, TravaPedido.Motivo.TELA, "teste")
    for filtro in ("travados", "todos"):
        assert _link(pedido) in _listar(client, filtro=filtro)
    assert _link(pedido) not in _listar(client, filtro="aberto")


def test_so_servicos_com_trava_aberta_e_servico_q_com_saldo_aparece_em_com_saldo(client, logado):
    # A conta de "Com saldo" é a da coluna Situação (`_tem_saldo_q`) e não tira o serviço.
    pedido = _so_servico(603)
    assert _link(pedido) not in _listar(client)
    servicos.travar_pedido(pedido.pk, TravaPedido.Motivo.TELA, "teste")
    assert _link(pedido) in _listar(client)


def test_so_servicos_com_trava_destravada_volta_a_ficar_fora(client, logado):
    pedido = _so_servico(603)
    servicos.travar_pedido(pedido.pk, TravaPedido.Motivo.TELA, "teste")
    TravaPedido.objects.filter(pedido=pedido).update(
        destravada_em=timezone.now(), destravada_por=logado
    )
    assert _link(pedido) not in _listar(client, filtro="todos")
    assert _link(pedido) not in _listar(client, filtro="travados")


def test_so_servicos_com_recebimento_aberto_aparece_em_aberto_com_saldo_e_todos(client, logado):
    pedido = _so_servico(603)
    recebimento_antigo(pedido, logado, {1: "1"})
    for filtro in ("aberto", "", "todos"):
        assert _link(pedido) in _listar(client, filtro=filtro)
    # O mesmo pelo exercício e pela busca do código do serviço.
    assert _link(pedido) in _listar(client, filtro="todos", exercicio="todos", q="800.004.002")


def test_so_servicos_com_recebimento_cancelado_nao_conta_como_pendencia(client, logado):
    pedido = _so_servico(603)
    recebimento_antigo(pedido, logado, {1: "1"}, status="CANCELADO")
    assert _link(pedido) not in _listar(client, filtro="todos")


def test_servico_em_segundo_plano_no_detalhe_e_no_recebimento(client, logado):
    misto = importar_pedido(
        [
            {"item": 1, "codigo": "800.004.002", "quantidade": "1", "controle": "T"},
            {"item": 2, "codigo": A, "quantidade": "5"},
        ]
    )
    for url in (_link(misto), reverse("compras:receber", args=[misto.pk])):
        texto = client.get(url).text
        assert texto.count('<tr class="texto-secundario texto-pequeno">') == 1
        assert 'Serviço · <span class="mono">800.004.002</span>' in texto
        # No detalhe o código é o botão que copia; no recebimento, o texto simples.
        assert texto.index(f">{A}</") < texto.index("Serviço ·")


def test_outras_traz_a_nao_confirmada_e_anulados_fica_vazio_com_o_aviso(client, logado):
    pedido = importar_pedido([{"item": 1, "codigo": C, "quantidade": "10"}], numped=numped(600))
    lancar(preparar(pedido, logado, {1: "4"}))
    tirar_da_importacao(pedido)
    outras = _listar(client, filtro="outras")
    assert _link(pedido) in outras and "Situação final não confirmada" in outras
    assert _link(pedido) not in _listar(client, filtro="concluidos")
    anulados = _listar(client, filtro="anulados")
    assert _link(pedido) not in anulados
    assert "só aparecem depois que a importação completa" in anulados


def test_aberto_e_travados_valem_em_qualquer_situacao(client, logado):
    concluido = pedido_concluido(logado)
    servicos.travar_pedido(concluido.pk, TravaPedido.Motivo.TELA, "teste")
    assert _link(concluido) in _listar(client, filtro="travados")
    assert _link(concluido) not in _listar(client, filtro="aberto")
    # Fora de Com saldo o subestado não aparece, mas o selo da trava sim.
    assert 'selo-aviso">Travado</span>' in _listar(client, filtro="travados")


def test_volta_com_saldo_tira_a_conclusao_deduzida(client, logado):
    concluido = pedido_concluido(logado)
    PedidoCompra.objects.filter(pk=concluido.pk).update(ausente_desde=None)
    item = item_do_pedido(concluido, 1)
    item.saldo_scpi = 3
    item.save()
    assert _link(concluido) not in _listar(client, filtro="concluidos")
    assert _link(concluido) in _listar(client)


def _cenarios(usuario):
    """Um pedido de cada situação do modo filtrado, mais as indicações."""
    pedidos = {"com_saldo": pedido_padrao()}
    pedidos["deduzido"] = pedido_concluido(usuario)
    parcial = importar_pedido([{"item": 1, "codigo": C, "quantidade": "8"}], numped=numped(610))
    lancar(preparar(parcial, usuario, {1: "3"}, nf="9100"))
    pedidos["ausente_nao_confirmado"] = tirar_da_importacao(parcial)
    pedidos["presente_zerado"] = importar_pedido(
        [{"item": 1, "codigo": B, "quantidade": "5", "ja_entrou": "5"}], numped=numped(620)
    )
    pedidos["so_valor"] = importar_pedido(
        [{"item": 1, "codigo": A, "quantidade": "5", "controle": "T"}], numped=numped(630)
    )
    pedidos["misto_com_saldo"] = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "5"},
            {"item": 2, "codigo": B, "quantidade": "5", "controle": "T"},
        ],
        numped=numped(640),
    )
    travado = pedido_concluido(usuario, numero=650, nf="9200")
    servicos.travar_pedido(travado.pk, TravaPedido.Motivo.TELA, "teste")
    pedidos["deduzido_travado"] = travado
    return pedidos


def test_a_preselecao_nunca_descarta_quem_a_regra_poe_no_filtro(logado):
    pedidos = _cenarios(logado)
    todos = list(PedidoCompra.objects.all())
    situacoes = consultas.situacoes_dos_pedidos(todos)
    consulta = PedidoCompra.objects.all()
    preselecionados = set(consultas.preselecao_situacao(consulta).values_list("pk", flat=True))
    for filtro in ("concluidos", "anulados", "outras"):
        esperado = {p.pk for p in todos if s.no_filtro(situacoes[p.pk], filtro)}
        assert esperado <= preselecionados, filtro
    # Todos traz todos, também os com saldo.
    from compras.views import _consulta_base

    assert {p.pk for p in filtrar(_consulta_base(ANO, ""), "todos")} == {p.pk for p in todos}
    assert situacoes[pedidos["deduzido"].pk].codigo == s.CONCLUIDO_DEDUZIDO
    assert situacoes[pedidos["deduzido_travado"].pk].codigo == s.CONCLUIDO_DEDUZIDO
    assert situacoes[pedidos["ausente_nao_confirmado"].pk].codigo == s.NAO_CONFIRMADA
    assert situacoes[pedidos["presente_zerado"].pk].codigo == s.NAO_CONFIRMADA
    assert situacoes[pedidos["so_valor"].pk].codigo == s.CONTROLE_VALOR_SITUACAO
    assert situacoes[pedidos["com_saldo"].pk].codigo == s.COM_SALDO
    assert situacoes[pedidos["misto_com_saldo"].pk].codigo == s.COM_SALDO


# --- Busca por NF (T014) ------------------------------------------------------------------------


def test_busca_por_nf_com_e_sem_zeros_e_em_qualquer_estado(client, logado):
    pedido = pedido_padrao()
    outro = importar_pedido([{"item": 1, "codigo": B, "quantidade": "5"}], numped=numped(700))
    recebimento = preparar(pedido, logado, {1: "5"}, nf="001234")
    for termo in ("1234", "001234"):
        texto = _listar(client, q=termo)
        assert _link(pedido) in texto and _link(outro) not in texto, termo
    assert _link(pedido) not in _listar(client, q="12345")
    servicos.cancelar_recebimento(recebimento.pk, logado, motivo="NF errada")
    assert Recebimento.objects.get(pk=recebimento.pk).status == Recebimento.Status.CANCELADO
    assert _link(pedido) in _listar(client, q="1234", filtro="todos")


def test_busca_por_nf_acha_a_entrada_de_fora_e_ignora_a_sem_nf(client, logado):
    pedido = pedido_padrao()
    sem_nf = importar_pedido([{"item": 1, "codigo": B, "quantidade": "5"}], numped=numped(700))
    entrada_fora(pedido, 3500, [(A, "UN", "1")], nf="4321")
    entrada_fora(sem_nf, 3501, [(B, "UN", "1")], nf="")
    texto = _listar(client, q="4321", filtro="todos")
    assert _link(pedido) in texto and _link(sem_nf) not in texto


def test_mesma_nf_em_dois_fornecedores_traz_os_dois_uma_vez_cada(client, logado):
    um = importar_pedido([{"item": 1, "codigo": A, "quantidade": "9"}], numped=numped(800))
    dois = importar_pedido(
        [{"item": 1, "codigo": B, "quantidade": "9"}], numped=numped(801), fornecedor="888"
    )
    preparar(um, logado, {1: "1"}, nf="555")
    preparar(dois, logado, {1: "1"}, nf="555")
    preparar(um, logado, {1: "1"}, nf="556")
    texto = _listar(client, q="555")
    assert texto.count(_link(um)) == 1 and texto.count(_link(dois)) == 1


# --- Exercício (T015) ---------------------------------------------------------------------------


def test_exercicio_padrao_todos_e_invalido(client, logado):
    atual = pedido_padrao()
    antigo = importar_pedido([{"item": 1, "codigo": B, "quantidade": "5"}], numped=numped(700))
    PedidoCompra.objects.filter(pk=antigo.pk).update(exercicio=ANO - 1, numero=514)
    padrao = _listar(client, q="514")
    assert _link(atual) in padrao and _link(antigo) not in padrao
    todos = _listar(client, q="514", exercicio="todos", filtro="todos")
    assert _link(atual) in todos and _link(antigo) in todos
    assert f"exercício {ANO - 1}" in todos
    so_antigo = _listar(client, q="514", exercicio=str(ANO - 1), filtro="todos")
    assert _link(antigo) in so_antigo and _link(atual) not in so_antigo
    invalido = _listar(client, q="514", exercicio="abc", filtro="todos")
    assert _link(atual) in invalido and _link(antigo) not in invalido
    # "²" passa no `isdigit()` e quebraria o `int`: volta ao corrente.
    sobrescrito = _listar(client, q="514", exercicio="²", filtro="todos")
    assert _link(atual) in sobrescrito and _link(antigo) not in sobrescrito


def test_receber_recusa_pedido_de_exercicio_anterior(client, logado):
    pedido = pedido_padrao()
    PedidoCompra.objects.filter(pk=pedido.pk).update(exercicio=ANO - 1)
    item = item_do_pedido(pedido, 1)
    resposta = client.post(
        reverse("compras:receber", args=[pedido.pk]),
        {
            "envio": str(uuid.uuid4()),
            "nf": "501",
            "data_recebimento": timezone.localdate().isoformat(),
            "observacao": "",
            f"marcar-{item.pk}": "1",
            f"qtd-{item.pk}": "1",
        },
    )
    assert resposta.status_code == 422
    assert not Recebimento.objects.exists()
    pagina = client.get(_link(pedido)).text
    assert "Receber total" not in pagina and "outro exercício" in pagina


# --- Resultado vazio (T016) ---------------------------------------------------------------------


def test_vazio_conta_as_outras_situacoes_e_leva_a_todos(client, logado):
    pedido = pedido_padrao()
    resposta = client.get(URL, {"q": "514", "filtro": "concluidos"})
    texto = resposta.text
    assert 'Nenhum pedido em "Concluídos" para "514"' in texto
    assert "1 pedido em outras situações" in texto
    link = resposta.context["vazio"]["link_todos"]
    assert parse_qs(link) == {"q": ["514"], "exercicio": [str(ANO)], "filtro": ["todos"]}
    assert _link(pedido) in client.get(URL + "?" + link).text


def test_vazio_sem_nenhum_oferece_todos_os_exercicios(client, logado):
    pedido_padrao()
    resposta = client.get(URL, {"q": "fornecedor que não existe"})
    assert "Nenhum pedido encontrado" in resposta.text
    assert "Procurar em todos os exercícios" in resposta.text
    link = urlparse("?" + resposta.context["vazio"]["link_exercicios"]).query
    assert parse_qs(link)["exercicio"] == ["todos"]


def test_os_links_de_filtro_levam_o_termo_e_o_exercicio(client, logado):
    pedido_padrao()
    resposta = client.get(URL, {"q": "514", "exercicio": str(ANO)})
    queries = {valor: parse_qs(q) for valor, _, q in resposta.context["filtros"]}
    assert queries["todos"] == {"q": ["514"], "exercicio": [str(ANO)], "filtro": ["todos"]}
    assert 'aria-current="page"' in resposta.text


# --- Última entrega (T017) ----------------------------------------------------------------------


def test_ultima_entrega_e_a_maior_data_entre_central_e_fora(client, logado):
    hoje = timezone.localdate()
    pedido = importar_pedido(
        [
            {"item": 1, "codigo": A, "quantidade": "10"},
            {"item": 2, "codigo": A, "quantidade": "10"},
        ],
        numped=numped(900),
    )
    lancar(preparar(pedido, logado, {1: "2"}, data=hoje - timedelta(days=1)))
    sem_entrega = pedido_padrao()
    assert consultas.ultima_entrega([pedido.pk]) == {pedido.pk: hoje - timedelta(days=1)}
    # A entrada de fora é ambígua por item (o código está nos dois), mas conta no pedido.
    entrada_fora(pedido, 3600, [(A, "UN", "1")], nf="77", data=hoje)
    assert consultas.ultima_entrega([pedido.pk, sem_entrega.pk]) == {pedido.pk: hoje}
    texto = _listar(client)
    assert f"{hoje:%d/%m/%Y}" in texto and "Sem entrega identificada" in texto
