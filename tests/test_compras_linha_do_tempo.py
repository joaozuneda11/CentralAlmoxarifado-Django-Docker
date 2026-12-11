"""A linha do tempo do pedido de compra (spec 016, US3, PR 2): ordem, blocos, cursor, a rota e o
texto de cada fonte."""

import importlib
from datetime import date, datetime, time, timedelta

import pytest
from django.apps import apps
from django.urls import reverse
from django.utils import timezone

from catalogo.models import Importacao
from compras import consultas, historico, servicos
from compras.historico import Evento
from compras.models import (
    AlteracaoRecebimento,
    ConferenciaRecebimento,
    ExtracaoEntradas,
    Recebimento,
    TentativaEntrada,
    TransicaoPedido,
    TravaPedido,
)
from pedidos.models import ExecucaoRobo
from tests.compras_cenario import (
    entrada_fora,
    importar_pedido,
    preparar,
    usuario_recebedor,
)
from tests.papeis import usuario_com

D = date(2026, 5, 10)


def _ev(dia=D, hora=time(10), tipo="trava", ident=1):
    return Evento(dia, hora, tipo, (ident,), f"{tipo} {ident}")


# --- Puros (T033) --------------------------------------------------------------------------------


def test_o_so_com_data_fica_no_topo_do_dia_e_os_empates_vao_pelo_tipo_e_pelo_id():
    so_data = _ev(hora=None, tipo="fora")
    tarde = _ev(hora=time(23, 59))
    visto = _ev(hora=time(9), tipo="visto")
    preparado = _ev(hora=time(9), tipo="preparado")
    trava_1, trava_2 = _ev(hora=time(9), ident=1), _ev(hora=time(9), ident=2)
    ontem = _ev(dia=D - timedelta(days=1), hora=None, tipo="fora")
    bloco, proximo = historico.cortar([visto, ontem, trava_1, so_data, preparado, tarde, trava_2])
    assert bloco == [so_data, tarde, trava_2, trava_1, preparado, visto, ontem]
    assert proximo is None


def _muitos(n):
    inicio = datetime(2026, 1, 1, 8)
    # Grupos de três no mesmo instante, para os empates.
    return [
        Evento(
            (inicio + timedelta(minutes=i // 3)).date(),
            (inicio + timedelta(minutes=i // 3)).time(),
            "trava",
            (i,),
            str(i),
        )
        for i in range(n)
    ]


def test_cem_eventos_sem_botao_e_cento_e_um_com_um_bloco_de_um():
    bloco, proximo = historico.cortar(_muitos(100))
    assert len(bloco) == 100 and proximo is None
    eventos = _muitos(101)
    bloco, proximo = historico.cortar(eventos)
    assert len(bloco) == 100 and proximo == bloco[-1].chave
    resto, fim = historico.cortar(eventos, proximo)
    assert len(resto) == 1 and fim is None and resto[0].texto == "0"


def test_cinco_mil_eventos_em_blocos_sem_perda_nem_repeticao():
    eventos = _muitos(5000)
    vistos, antes = [], None
    while True:
        bloco, antes = historico.cortar(eventos, antes)
        vistos.extend(e.texto for e in bloco)
        if antes is None:
            break
        antes = historico.ler_cursor(historico.cursor(antes))  # ida e volta assinada
    assert len(vistos) == 5000 and len(set(vistos)) == 5000
    assert vistos == [str(i) for i in range(4999, -1, -1)]


def test_cursor_alterado_ou_lixo_e_recusado():
    texto = historico.cursor(_ev().chave)
    assert historico.ler_cursor(texto) == _ev().chave
    for ruim in ("", "lixo", texto[:-2] + "xx"):
        with pytest.raises(ValueError):
            historico.ler_cursor(ruim)


# --- Banco: fontes, rota e cobertura ------------------------------------------------------------


@pytest.fixture
def usuario():
    return usuario_recebedor()


@pytest.fixture
def pedido():
    return importar_pedido(
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "100", "ja_entrou": "40"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "20"},
        ]
    )


def _textos(pedido, antes=None):
    bloco, _ = consultas.eventos_do_pedido(pedido, antes)
    return [e.texto for e in bloco]


@pytest.mark.django_db
def test_importacao_mostra_visto_posicao_inicial_mudanca_e_classificacao(pedido):
    importar_pedido(
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "100", "ja_entrou": "100"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "20"},
        ]
    )
    textos = _textos(pedido)
    hoje = timezone.localdate()
    # O aumento sem recebimento trava o pedido no mesmo instante: a trava vem por cima.
    assert textos[:2] == [
        "Travado: Já Entrou não explicado",
        "Item 1: já entrou 40 → 100; saldo 60 → 0",
    ]
    assert f"Visto pela primeira vez na importação de {hoje:%d/%m/%Y}" == textos[-1]
    assert (
        "Posição inicial do item 1: pedido 100, anulado 0, subpedido 0, já entrou 40, saldo 60"
        in textos
    )
    assert "Situação registrada: Com saldo" in textos


@pytest.mark.django_db
def test_cada_fonte_aparece_com_o_texto_do_contrato(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"}, nf="1234")
    item = pedido.itens.get(item=1)
    assert servicos.editar_recebimento(
        r.pk,
        usuario,
        versao=1,
        nf="1234",
        data_recebimento=r.data_recebimento,
        itens={item.pk: "11"},
    ).ok
    r2 = preparar(pedido, usuario, {2: "1"}, nf="777")
    assert servicos.cancelar_recebimento(r2.pk, usuario, motivo="NF devolvida").ok
    execucao = ExecucaoRobo.objects.create(robo="ENTRADAS")
    for ordem, resultado in enumerate(("VERIFICAR", "ERRO"), start=1):
        TentativaEntrada.objects.create(
            execucao=ExecucaoRobo.objects.create(robo="ENTRADAS"),
            ordem=ordem,
            recebimento=r,
            versao=2,
            resultado=resultado,
        )
    TentativaEntrada.objects.create(
        execucao=execucao,
        ordem=3,
        recebimento=r,
        versao=2,
        resultado="IGNORADA",
        foto={"liberada": "por 12345 em 10/05/2026 10:00"},
    )
    assert servicos.ligar_a_mao(r.pk, "003588/26", timezone.now()).ok
    imp = Importacao.objects.create(tipo="ENTRADAS", situacao="SUCESSO")
    extracao = ExtracaoEntradas.objects.create(importacao=imp, motivo="MANUAL")
    for veredito in ("AGUARDANDO", "COMPROVADO", "COMPROVADO", "DIVERGENTE"):
        ConferenciaRecebimento.objects.create(
            recebimento=r,
            extracao=ExtracaoEntradas.objects.create(
                importacao=Importacao.objects.create(tipo="ENTRADAS", situacao="SUCESSO"),
                motivo="MANUAL",
            )
            if veredito != "AGUARDANDO"
            else extracao,
            tipo="LANCAMENTO",
            veredito=veredito,
        )
    entrada_fora(pedido, 3601, [("006.011.020", "UN", "5")], nf="5678")
    trava = servicos.travar_pedido(pedido.pk, TravaPedido.Motivo.FORA_DO_CENTRAL, "detalhe")
    TravaPedido.objects.filter(pk=trava.pk).update(
        destravada_em=timezone.now(),
        destravada_por=usuario,
        motivo_destrave="conferido no SCPI",
    )
    TransicaoPedido.objects.create(
        pedido=pedido,
        importacao=imp,
        momento=timezone.now(),
        tipo="SAIU",
    )
    textos = _textos(pedido)
    rc, rc2 = r.rotulo, r2.rotulo
    nome = usuario.get_full_name() or usuario.username
    esperados = [
        f"{rc} preparado por {nome} (NF 1234)",
        f"{rc} alterado por {nome} (versão 2)",
        f"{rc2} cancelado por {nome}: NF devolvida",
        f"{rc} em verificação",
        f"{rc} com erro",
        f"{rc} liberado para relançar",
        f"{rc} ligado à requisição 003588/26 à mão",
        f"Conferência do {rc}: Comprovado",
        f"Conferência do {rc}: Divergente",
        "Entrada fora do Central: requisição 003601/26, NF 5678",
        "Travado: Entrada feita fora do Central",
        f"Destravado por {nome}: conferido no SCPI",
        "Saiu da importação",
    ]
    for texto in esperados:
        assert texto in textos, texto
    assert textos.count(f"Conferência do {rc}: Comprovado") == 1
    assert not any("lançado pelo robô" in t for t in textos)  # o ligado à mão nunca é do robô
    # O só com data (a entrada de fora, de hoje) fica acima de tudo o que é de hoje.
    assert textos[0] == "Entrada fora do Central: requisição 003601/26, NF 5678"


@pytest.mark.django_db
def test_a_preparacao_mostra_a_nf_de_entao_e_a_edicao_a_troca(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"}, nf="1234")
    item = pedido.itens.get(item=1)
    assert servicos.editar_recebimento(
        r.pk,
        usuario,
        versao=1,
        nf="999",
        data_recebimento=r.data_recebimento,
        itens={item.pk: "10"},
    ).ok
    assert servicos.editar_recebimento(
        r.pk,
        usuario,
        versao=2,
        nf="888",
        data_recebimento=r.data_recebimento,
        itens={item.pk: "10"},
    ).ok
    textos = _textos(pedido)
    nome = usuario.get_full_name() or usuario.username
    assert f"{r.rotulo} preparado por {nome} (NF 1234)" in textos
    assert f"{r.rotulo} alterado por {nome} (versão 2): NF 1234 trocada" in textos
    assert f"{r.rotulo} alterado por {nome} (versão 3): NF 999 trocada" in textos


@pytest.mark.django_db
def test_recebimento_editado_antes_do_historico_nao_mostra_a_nf_da_preparacao(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"}, nf="1234")
    AlteracaoRecebimento.objects.create(
        recebimento=r,
        pedido=pedido,
        versao=1,
        momento=timezone.now(),
        legado=True,
        tipo="ALTERADO",
    )
    bloco, _ = consultas.eventos_do_pedido(pedido)
    (preparado,) = [e for e in bloco if e.tipo == "preparado"]
    nome = usuario.get_full_name() or usuario.username
    assert preparado.texto == f"{r.rotulo} preparado por {nome}"
    assert "não registrada" in preparado.detalhe


@pytest.mark.django_db
def test_conferencias_mostram_a_primeira_e_cada_mudanca_mesmo_a_volta(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    for veredito in ("COMPROVADO", "COMPROVADO", "DIVERGENTE", "DIVERGENTE", "COMPROVADO"):
        ConferenciaRecebimento.objects.create(
            recebimento=r,
            extracao=ExtracaoEntradas.objects.create(
                importacao=Importacao.objects.create(tipo="ENTRADAS", situacao="SUCESSO"),
                motivo="MANUAL",
            ),
            tipo="REVISAO",
            veredito=veredito,
        )
    conferencias = [t for t in _textos(pedido) if t.startswith("Conferência")]
    assert conferencias == [
        f"Conferência do {r.rotulo}: Comprovado",
        f"Conferência do {r.rotulo}: Divergente",
        f"Conferência do {r.rotulo}: Comprovado",
    ]


def test_os_valores_do_historico_mostram_todas_as_casas():
    from decimal import Decimal

    assert consultas._numero(Decimal("1.000001")) == "1,000001"
    assert consultas._numero(Decimal("60.000000")) == "60"
    assert consultas._numero(Decimal("0.500000")) == "0,5"


@pytest.mark.django_db
def test_tentativa_lancada_pelo_robo(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    Recebimento.objects.filter(pk=r.pk).update(
        status="LANCADO",
        requisicao_scpi="003588/26",
        lancado_em=timezone.now(),
        via="ROBO",
    )
    TentativaEntrada.objects.create(
        execucao=ExecucaoRobo.objects.create(robo="ENTRADAS"),
        ordem=1,
        recebimento=r,
        versao=1,
        resultado="LANCADA",
        requisicao="003588/26",
    )
    assert f"{r.rotulo} lançado pelo robô, requisição 003588/26" in _textos(pedido)


def _cinco_mil_transicoes(pedido):
    imp = Importacao.objects.create(tipo="PEDIDOS_COMPRA", situacao="SUCESSO")
    inicio = timezone.now() - timedelta(days=30)
    TransicaoPedido.objects.bulk_create(
        TransicaoPedido(
            pedido=pedido,
            importacao=imp,
            momento=inicio + timedelta(minutes=i // 4),  # empates de quatro
            tipo=("SAIU", "VOLTOU")[i % 2],
        )
        for i in range(5000)
    )


@pytest.mark.django_db
def test_rota_em_blocos_sem_perda_nem_repeticao(client, pedido, usuario):
    _cinco_mil_transicoes(pedido)
    client.force_login(usuario)
    resposta = client.get(reverse("compras:pedido", args=[pedido.pk]))
    assert resposta.status_code == 200
    total = len(consultas.eventos_do_pedido(pedido)[0])
    assert total == 100 and "Ver eventos anteriores" in resposta.content.decode()
    vistos, antes = [], None
    while True:
        bloco, antes = consultas.eventos_do_pedido(pedido, antes)
        vistos.extend((e.tipo, e.id) for e in bloco)
        if antes is None:
            break
        resposta = client.get(
            reverse("compras:pedido_historico", args=[pedido.pk]),
            {"antes": historico.cursor(antes)},
        )
        assert resposta.status_code == 200
    assert len(vistos) == len(set(vistos))
    assert sum(1 for t, _ in vistos if t in ("saiu", "voltou")) == 5000


@pytest.mark.django_db
def test_rota_exige_a_permissao_e_recusa_cursor_invalido(client, pedido, usuario):
    url = reverse("compras:pedido_historico", args=[pedido.pk])
    client.force_login(usuario_com(username="99999"))
    assert client.get(url).status_code == 403
    client.force_login(usuario)
    assert client.get(url, {"antes": "lixo"}).status_code == 400
    assert client.post(url).status_code == 405
    cursor = historico.cursor((timezone.localdate() + timedelta(days=1), 1, time.min, 0, (0,)))
    resposta = client.get(url, {"antes": cursor})
    assert resposta.status_code == 200 and "Visto pela primeira vez" in resposta.content.decode()
    # A identidade estável de cada evento, que o `scripts/medir_compras.py` confere no percurso.
    from scripts.medir_compras import RE_EVENTO

    identidades = RE_EVENTO.findall(resposta.content.decode())
    assert f"visto-{pedido.pk}" in identidades and len(set(identidades)) == len(identidades)


@pytest.mark.django_db
def test_pedido_legado_mostra_o_inicio_da_cobertura(client, pedido, usuario):
    pedido.__class__.objects.filter(pk=pedido.pk).update(criado_por=None)
    pedido.refresh_from_db()
    inicio = consultas.inicio_do_historico()
    assert inicio == timezone.localdate()  # a data do primeiro registro gravado
    textos = _textos(pedido)
    assert textos[-1] == f"Visto desde antes de {inicio:%d/%m/%Y}"
    client.force_login(usuario)
    pagina = client.get(reverse("compras:pedido", args=[pedido.pk])).content.decode()
    assert f"Histórico completo desde {inicio:%d/%m/%Y}" in pagina


@pytest.mark.django_db
def test_sem_registro_algum_a_cobertura_e_a_data_da_migration():
    assert consultas.inicio_do_historico() == consultas.INICIO_HISTORICO_PADRAO


@pytest.mark.django_db
def test_a_edicao_de_um_recebimento_tambem_abre_a_cobertura_e_o_legado_nao():
    momento = timezone.make_aware(datetime(2026, 12, 12, 10))
    pedido = importar_pedido([{"item": 1, "codigo": "006.011.020", "quantidade": "1"}])
    r = preparar(pedido, usuario_recebedor(), {1: "1"})
    # Sem nenhum registro das importações (cenário da primeira ação depois da implantação).
    from compras.models import ClassificacaoPedido, MudancaItemPedido

    MudancaItemPedido.objects.all().delete()
    ClassificacaoPedido.objects.all().delete()
    comum = {"recebimento": r, "pedido": pedido, "versao": 1, "tipo": "ALTERADO"}
    AlteracaoRecebimento.objects.create(**comum, momento=momento - timedelta(days=30), legado=True)
    assert consultas.inicio_do_historico() == consultas.INICIO_HISTORICO_PADRAO
    AlteracaoRecebimento.objects.create(**comum, momento=momento)
    assert consultas.inicio_do_historico() == date(2026, 12, 12)


# --- Recebimento legado (T055) ------------------------------------------------------------------


def _migracao():
    return importlib.import_module("compras.migrations.0011_linha_do_tempo")


@pytest.mark.django_db
def test_o_legado_preserva_o_alterado_em_mesmo_depois_de_uma_edicao_nova(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    r2 = preparar(pedido, usuario, {2: "1"}, nf="777")
    antigo = timezone.now() - timedelta(days=40)
    Recebimento.objects.filter(pk=r.pk).update(alterado_em=antigo, versao=3)
    Recebimento.objects.filter(pk=r2.pk).update(
        alterado_em=antigo, status="CANCELADO", motivo_cancelamento="NF errada", chave_nf=None
    )
    AlteracaoRecebimento.objects.all().delete()
    _migracao().alteracoes_legadas(apps, None)
    item = pedido.itens.get(item=1)
    assert servicos.editar_recebimento(
        r.pk, usuario, versao=3, nf=r.nf, data_recebimento=r.data_recebimento, itens={item.pk: "9"}
    ).ok
    legados = AlteracaoRecebimento.objects.filter(legado=True).order_by("recebimento_id")
    assert [(a.recebimento_id, a.tipo, a.momento, a.autor_id) for a in legados] == [
        (r.pk, "ALTERADO", antigo, None),
        (r2.pk, "CANCELADO", antigo, None),
    ]
    textos = _textos(pedido)
    dia = timezone.localdate(antigo)
    assert f"{r.rotulo}: última alteração em {dia:%d/%m/%Y}, anterior ao histórico" in textos
    assert f"{r2.rotulo} cancelado: NF errada" in textos
    assert not any(t.startswith(f"{r2.rotulo}: última alteração") for t in textos)
    assert any(t.startswith(f"{r.rotulo} alterado por") for t in textos)
