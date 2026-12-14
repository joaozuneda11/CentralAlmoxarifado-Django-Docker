"""O serviço dos recebimentos (`compras.servicos`): US1, cenários 1 a 8."""

import threading
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connections
from django.utils import timezone

from catalogo.models import Importacao
from compras import consultas, regras, servicos
from compras.models import AlteracaoRecebimento, ItemRecebimento, Recebimento
from pedidos.regras import qtd_br
from tests.compras_cenario import (
    ANO,
    DATA_DO_PEDIDO,
    importar_pedido,
    item_do_pedido,
    pedido_padrao,
    preparar,
    recebimento_antigo,
    usuario_recebedor,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def usuario():
    return usuario_recebedor()


@pytest.fixture
def pedido():
    return pedido_padrao()


def _itens(pedido, **por_numero):
    """{número → quantidade} (`n1="10"`) em {id do item → quantidade}."""
    ids = {i.item: i.pk for i in pedido.itens.all()}
    return {ids[int(chave[1:])]: q for chave, q in por_numero.items()}


def _preparar_resp(pedido, usuario, nf="501", envio=None, itens=None, **kw):
    return servicos.preparar_recebimento(
        pedido.pk,
        usuario,
        envio=envio or uuid.uuid4(),
        nf=nf,
        data_recebimento=kw.pop("data", timezone.localdate()),
        observacao=kw.pop("observacao", ""),
        itens=itens if itens is not None else _itens(pedido, n1="10"),
        **kw,
    )


def _livre(pedido, numero):
    return {linha.numero: linha for linha in consultas.saldos_do_pedido(pedido)}[numero].saldo_livre


def _erros(resposta):
    return {(e.campo, e.mensagem) for e in resposta.erros}


# --- cenário 1: "total" e saldo livre ----------------------------------------------------------


def test_total_sugere_o_saldo_livre_de_cada_item_e_o_saldo_vira_reservado(pedido, usuario):
    linhas = consultas.saldos_do_pedido(pedido)
    sugestao = regras.sugestao_total(linhas)
    assert {linhas_.numero: sugestao[linhas_.item_id] for linhas_ in linhas} == {
        1: Decimal("50"),
        2: Decimal("20"),
    }
    resposta = _preparar_resp(pedido, usuario, itens={i: qtd_br(q) for i, q in sugestao.items()})
    assert resposta.ok and resposta.recebimento.status == "PREPARADO"
    assert resposta.mensagem == f"{resposta.recebimento.rotulo} preparado: vai para a fila do robô."
    assert _livre(pedido, 1) == 0 and _livre(pedido, 2) == 0


def test_o_recebimento_guarda_nf_sem_zeros_fornecedor_e_quem_preparou(pedido, usuario):
    resposta = _preparar_resp(pedido, usuario, nf="000000000501", observacao="  portaria  ")
    r = resposta.recebimento
    assert (r.nf, r.chave_nf, r.fornecedor_codigo) == ("501", "19502:501", "19502")
    assert (r.observacao, r.preparado_por, r.versao) == ("portaria", usuario, 1)
    assert r.rotulo == f"RC-{r.pk:04d}"


def test_acima_do_saldo_livre_e_recusado_e_nada_e_gravado(pedido, usuario):
    resposta = _preparar_resp(pedido, usuario, itens=_itens(pedido, n1="51"))
    assert not resposta.ok
    assert (
        f"item-{item_do_pedido(pedido, 1).pk}",
        "Item 1: o saldo livre é 50; informe até 50.",
    ) in _erros(resposta)
    assert not Recebimento.objects.exists() and not ItemRecebimento.objects.exists()


def test_parcial_reserva_so_o_que_foi_pedido(pedido, usuario):
    preparar(pedido, usuario, {1: "20"})
    assert _livre(pedido, 1) == Decimal("30") and _livre(pedido, 2) == Decimal("20")


def test_saldo_livre_100_30_20(usuario):
    pedido = importar_pedido([{"item": 1, "codigo": "006.011.020", "quantidade": "100"}])
    preparar(pedido, usuario, {1: "30"}, nf="1")
    preparar(pedido, usuario, {1: "20"}, nf="2")
    assert _livre(pedido, 1) == Decimal("50")


# --- NF única -------------------------------------------------------------------------------


def test_nf_repetida_do_mesmo_fornecedor_e_recusada_com_e_sem_zeros(pedido, usuario):
    primeiro = preparar(pedido, usuario, {1: "5"}, nf="501")
    for nf in ("501", "000501"):
        resposta = _preparar_resp(pedido, usuario, nf=nf, itens=_itens(pedido, n2="5"))
        assert not resposta.ok
        assert (
            "nf",
            f"A NF 501 deste fornecedor já está no recebimento {primeiro.rotulo}.",
        ) in _erros(resposta)


def test_a_mesma_nf_de_outro_fornecedor_vale(pedido, usuario):
    preparar(pedido, usuario, {1: "5"}, nf="501")
    outro = importar_pedido(
        [{"item": 1, "codigo": "006.011.020", "quantidade": "10"}],
        fornecedor="777",
        numped=f"00515/{ANO % 100:02d}",
    )
    assert preparar(outro, usuario, {1: "5"}, nf="501").chave_nf == "777:501"


def test_nf_de_recebimento_cancelado_sem_tentativa_fica_livre(pedido, usuario):
    primeiro = preparar(pedido, usuario, {1: "5"}, nf="501")
    assert servicos.cancelar_recebimento(primeiro.pk, usuario, motivo="NF errada").ok
    primeiro.refresh_from_db()
    assert primeiro.status == "CANCELADO" and primeiro.chave_nf is None and primeiro.nf == "501"
    assert preparar(pedido, usuario, {1: "5"}, nf="501").chave_nf == "19502:501"


def test_nf_de_cancelado_depois_de_tentativa_continua_usada(pedido, usuario):
    """Um recebimento cancelado depois de uma tentativa em verificação (criado direto no banco)
    mantém a `chave_nf`: a NF não volta a ficar livre."""
    Recebimento.objects.create(
        pedido=pedido,
        nf="501",
        fornecedor_codigo="19502",
        chave_nf="19502:501",
        data_recebimento=timezone.localdate(),
        status="CANCELADO",
        preparado_por=usuario,
    )
    resposta = _preparar_resp(pedido, usuario, nf="501")
    assert not resposta.ok and "nf" in {e.campo for e in resposta.erros}


# --- datas e quantidades ---------------------------------------------------------------------


def test_datas_fora_do_intervalo_sao_recusadas(pedido, usuario):
    hoje = timezone.localdate()
    futura = _preparar_resp(pedido, usuario, data=hoje + timedelta(days=1))
    assert ("data_recebimento", "A data do recebimento não pode ser depois de hoje.") in _erros(
        futura
    )
    antes = _preparar_resp(pedido, usuario, data=DATA_DO_PEDIDO - timedelta(days=1))
    assert any("antes da data do pedido" in m for _, m in _erros(antes))
    assert _preparar_resp(pedido, usuario, data=DATA_DO_PEDIDO).ok


@pytest.mark.parametrize("texto", ["1.5", "0", "-2", "1,2345", "abc", ""])
def test_quantidades_invalidas_sao_recusadas(pedido, usuario, texto):
    resposta = _preparar_resp(pedido, usuario, itens=_itens(pedido, n1=texto))
    assert not resposta.ok and not Recebimento.objects.exists()


def test_quantidade_fracionada_ate_tres_casas_e_aceita(pedido, usuario):
    r = preparar(pedido, usuario, {1: "1,5"})
    assert r.itens.get().quantidade == Decimal("1.500")


def test_nenhum_item_e_recusado(pedido, usuario):
    resposta = _preparar_resp(pedido, usuario, itens={})
    assert ("itens", "Marque ao menos um item.") in _erros(resposta)


def test_item_de_outro_pedido_e_recusado(pedido, usuario):
    outro = importar_pedido([{"item": 1, "codigo": "006.011.020"}], numped=f"00515/{ANO % 100:02d}")
    resposta = _preparar_resp(pedido, usuario, itens={item_do_pedido(outro, 1).pk: "1"})
    assert not resposta.ok and any("não é deste pedido" in m for _, m in _erros(resposta))


# --- edição e cancelamento ------------------------------------------------------------------


def _editar(recebimento, usuario, **kw):
    padrao = dict(
        versao=recebimento.versao,
        nf=recebimento.nf,
        data_recebimento=recebimento.data_recebimento,
        observacao=recebimento.observacao,
        itens={i.item_id: str(i.quantidade).replace(".", ",") for i in recebimento.itens.all()},
    )
    padrao.update(kw)
    return servicos.editar_recebimento(recebimento.pk, usuario, **padrao)


def test_editar_ajusta_o_saldo_e_soma_a_versao(pedido, usuario):
    r = preparar(pedido, usuario, {1: "40"})
    assert _livre(pedido, 1) == 10
    resposta = _editar(r, usuario, itens=_itens(pedido, n1="45", n2="3"))
    assert resposta.ok
    r.refresh_from_db()
    assert (r.versao, r.alterado_por) == (2, usuario)
    assert _livre(pedido, 1) == 5 and _livre(pedido, 2) == 17


def test_editar_nao_conta_a_propria_reserva(pedido, usuario):
    r = preparar(pedido, usuario, {1: "50"})
    assert _editar(r, usuario, itens=_itens(pedido, n1="50")).ok


def test_editar_com_a_versao_antiga_e_recusado(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    assert _editar(r, usuario, itens=_itens(pedido, n1="11")).ok
    resposta = _editar(r, usuario, versao=1, itens=_itens(pedido, n1="12"))
    assert not resposta.ok and resposta.motivo == "versao"
    assert resposta.mensagem == servicos.MENSAGEM_VERSAO


def test_reenvio_igual_da_edicao_e_sucesso(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    novos = _itens(pedido, n1="11")
    assert _editar(r, usuario, itens=novos).ok
    reenvio = _editar(r, usuario, versao=1, itens=novos)
    assert reenvio.ok and reenvio.reenvio


def test_editar_depois_de_tentativa_e_recusado(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    Recebimento.objects.filter(pk=r.pk).update(status="VERIFICAR")
    r.refresh_from_db()
    resposta = _editar(r, usuario)
    assert not resposta.ok and resposta.motivo == "tentativa"
    assert resposta.mensagem == servicos.MENSAGEM_TENTATIVA


def test_cancelar_depois_de_tentativa_e_recusado(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    Recebimento.objects.filter(pk=r.pk).update(status="VERIFICAR", chave_nf="19502:501")
    resposta = servicos.cancelar_recebimento(r.pk, usuario, motivo="x")
    assert not resposta.ok and resposta.motivo == "tentativa"


def test_cancelar_exige_motivo_e_libera_o_saldo(pedido, usuario):
    r = preparar(pedido, usuario, {1: "50"})
    assert servicos.cancelar_recebimento(r.pk, usuario, motivo="  ").motivo == "motivo"
    assert servicos.cancelar_recebimento(r.pk, usuario, motivo="NF devolvida").ok
    assert _livre(pedido, 1) == 50


def test_editar_um_erro_o_devolve_a_fila(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    Recebimento.objects.filter(pk=r.pk).update(status="ERRO", mensagem="falha")
    r.refresh_from_db()
    assert _editar(r, usuario).ok
    r.refresh_from_db()
    assert (r.status, r.mensagem) == ("PREPARADO", "")


# --- reenvio com o mesmo `envio` ------------------------------------------------------------


def test_reenvio_de_recebimento_cancelado_nao_informa_sucesso(pedido, usuario):
    envio = uuid.uuid4()
    primeiro = _preparar_resp(pedido, usuario, envio=envio)
    assert servicos.cancelar_recebimento(primeiro.recebimento.pk, usuario, motivo="NF devolvida").ok
    segundo = _preparar_resp(pedido, usuario, envio=envio)
    assert not segundo.ok and segundo.motivo == "cancelado"
    assert "foi cancelado" in segundo.mensagem and segundo.recebimento == primeiro.recebimento
    assert Recebimento.objects.count() == 1 and _livre(pedido, 1) == 50


def test_reenvio_igual_devolve_o_mesmo_recebimento(pedido, usuario):
    envio = uuid.uuid4()
    primeiro = _preparar_resp(pedido, usuario, envio=envio)
    segundo = _preparar_resp(pedido, usuario, envio=envio)
    assert segundo.ok and segundo.reenvio and segundo.recebimento == primeiro.recebimento
    assert Recebimento.objects.count() == 1 and _livre(pedido, 1) == 40


def test_reenvio_diferente_e_divergente(pedido, usuario):
    envio = uuid.uuid4()
    primeiro = _preparar_resp(pedido, usuario, envio=envio)
    segundo = _preparar_resp(pedido, usuario, envio=envio, itens=_itens(pedido, n1="11"))
    assert not segundo.ok and segundo.divergente
    assert segundo.mensagem == (
        "Este recebimento já foi gravado com outros dados. "
        f"Abra o {primeiro.recebimento.rotulo} para conferir."
    )
    assert Recebimento.objects.count() == 1


# --- pedido que não aceita recebimento ------------------------------------------------------


def test_pedido_travado_recusa(pedido, usuario):
    servicos.travar_pedido(pedido.pk, "TELA", "o SCPI mudou")
    resposta = _preparar_resp(pedido, usuario)
    assert ("pedido", "Este pedido não aceita recebimento: o pedido está travado.") in _erros(
        resposta
    )


def test_pedido_ausente_e_de_outro_exercicio_recusam(pedido, usuario):
    imp = Importacao.objects.create(tipo="PEDIDOS_COMPRA")
    type(pedido).objects.filter(pk=pedido.pk).update(ausente_desde=imp)
    pedido.refresh_from_db()
    assert any("não veio" in m for _, m in _erros(_preparar_resp(pedido, usuario)))
    type(pedido).objects.filter(pk=pedido.pk).update(ausente_desde=None, exercicio=ANO - 1)
    pedido.refresh_from_db()
    assert any("outro exercício" in m for _, m in _erros(_preparar_resp(pedido, usuario)))


def test_anulacao_depois_do_preparado_pede_conferencia_e_zera_o_saldo_livre(pedido, usuario):
    preparar(pedido, usuario, {1: "50"})
    # O SCPI anulou 30: o saldo caiu para 20, e o reservado (50) passou dele.
    item = item_do_pedido(pedido, 1)
    item.anulado, item.saldo_scpi = Decimal("30"), Decimal("20")
    item.save()
    assert consultas.estado_do_pedido(pedido) == "precisa_conferencia"
    assert _livre(pedido, 1) == 0
    assert not _preparar_resp(pedido, usuario, nf="9", itens=_itens(pedido, n1="1")).ok


def test_item_indisponivel_e_recusado_com_o_motivo(pedido, usuario):
    from catalogo.models import Material

    Material.objects.filter(codigo="006.011.020").update(oculto=True)
    resposta = _preparar_resp(pedido, usuario)
    assert any("oculto" in m for _, m in _erros(resposta))


# --- destravar ----------------------------------------------------------------------------


def test_destravar_exige_motivo_e_importacao_posterior(pedido, usuario):
    servicos.travar_pedido(pedido.pk, "TELA", "o SCPI mudou")
    assert servicos.destravar_pedido(pedido.pk, usuario, motivo="").motivo == "motivo"
    antes = servicos.destravar_pedido(pedido.pk, usuario, motivo="conferi no SCPI")
    assert not antes.ok and antes.motivo == "importacao"
    assert "antes da trava" in antes.mensagem
    importar_pedido(  # uma importação depois da trava, sem mudar o "Já Entrou"
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "100", "ja_entrou": "50"},
            {"item": 2, "codigo": "023.003.004", "quantidade": "20"},
        ]
    )
    depois = servicos.destravar_pedido(pedido.pk, usuario, motivo="conferi no SCPI")
    assert depois.ok and not consultas.travas_abertas(pedido)


# --- concorrência (cenário 7) -----------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_duas_pessoas_ao_mesmo_tempo_nunca_reservam_mais_que_o_saldo():
    usuario = usuario_recebedor()
    pedido = pedido_padrao()
    item_id = item_do_pedido(pedido, 1).pk
    largada = threading.Barrier(2)
    respostas = []

    def tentar(nf):
        try:
            largada.wait()
            respostas.append(
                servicos.preparar_recebimento(
                    pedido.pk,
                    usuario,
                    envio=uuid.uuid4(),
                    nf=nf,
                    data_recebimento=timezone.localdate(),
                    itens={item_id: "50"},
                )
            )
        finally:
            connections.close_all()

    threads = [threading.Thread(target=tentar, args=(nf,)) for nf in ("1", "2")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(r.ok for r in respostas) == [False, True]
    recusa = next(r for r in respostas if not r.ok)
    assert any("o saldo livre é 0" in e.mensagem for e in recusa.erros)
    reservado = sum(i.quantidade for i in ItemRecebimento.objects.all())
    assert reservado <= item_do_pedido(pedido, 1).saldo_scpi


# --- a importação de outro exercício não libera a reserva ---------------------------------------


def _lancado_visivel_agora(pedido, usuario):
    """Lançado e visível no SCPI depois da importação que criou o pedido: só uma importação
    começada daqui em diante o libera."""
    r = preparar(pedido, usuario, {1: "10"})
    Recebimento.objects.filter(pk=r.pk).update(
        status="LANCADO",
        requisicao_scpi="000123/26",
        visivel_desde=timezone.now(),
    )
    return r


def test_importacao_de_outro_exercicio_nao_libera_a_reserva_do_lancado(pedido, usuario):
    _lancado_visivel_agora(pedido, usuario)
    Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA,
        situacao=Importacao.Situacao.SUCESSO,
        exercicio=ANO - 1,
    )
    assert _livre(pedido, 1) == 40


def test_importacao_do_mesmo_exercicio_libera_a_reserva_do_lancado(pedido, usuario):
    _lancado_visivel_agora(pedido, usuario)
    Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA, situacao=Importacao.Situacao.SUCESSO, exercicio=ANO
    )
    assert _livre(pedido, 1) == 50


def test_importacao_sem_exercicio_registrado_vale_para_qualquer_um(pedido, usuario):
    _lancado_visivel_agora(pedido, usuario)
    Importacao.objects.create(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA, situacao=Importacao.Situacao.SUCESSO
    )
    assert _livre(pedido, 1) == 50


# --- "teve tentativa" pela tentativa do robô (PR 4) ----------------------------------------


def _tentativa(r, resultado):
    from compras.models import TentativaEntrada
    from pedidos.models import ExecucaoRobo

    execucao = ExecucaoRobo.objects.create(robo="ENTRADAS")
    return TentativaEntrada.objects.create(
        execucao=execucao, ordem=1, recebimento=r, versao=r.versao, resultado=resultado
    )


@pytest.mark.parametrize("resultado", ["LANCADA", "VERIFICAR"])
def test_tentativa_lancada_ou_a_verificar_trava_a_edicao_e_o_cancelamento(
    pedido, usuario, resultado
):
    r = preparar(pedido, usuario, {1: "10"})
    _tentativa(r, resultado)
    assert servicos.tem_tentativa(r)
    assert _editar(r, usuario).motivo == "tentativa"
    assert servicos.cancelar_recebimento(r.pk, usuario, motivo="x").motivo == "tentativa"


@pytest.mark.parametrize("resultado", ["ERRO", "IGNORADA"])
def test_tentativa_que_nao_passou_pelo_salvar_nao_conta(pedido, usuario, resultado):
    r = preparar(pedido, usuario, {1: "10"})
    _tentativa(r, resultado)
    assert not servicos.tem_tentativa(r)
    assert servicos.cancelar_recebimento(r.pk, usuario, motivo="NF devolvida").ok


# --- O serviço (código 800.) não é recebido pelo Central (revisão do PR 29) ----------------------

SERVICO = "800.004.002"
MOTIVO_SERVICO = "é um serviço: o Central não recebe serviços"


def _com_servico():
    """Um material (item 1) e um serviço com controle Q, cadastro visível e saldo (item 2)."""
    return importar_pedido(
        [
            {"item": 1, "codigo": "006.011.020", "quantidade": "100"},
            {"item": 2, "codigo": SERVICO, "quantidade": "5"},
        ]
    )


def test_preparar_recusa_o_servico_e_nao_grava_nada(usuario):
    pedido = _com_servico()
    resposta = servicos.preparar_recebimento(
        pedido.pk,
        usuario,
        envio=uuid.uuid4(),
        nf="701",
        data_recebimento=timezone.localdate(),
        itens=_itens(pedido, n1="10", n2="1"),
    )
    assert not resposta.ok and resposta.motivo == "erros"
    assert any(MOTIVO_SERVICO in e.mensagem for e in resposta.erros)
    assert not Recebimento.objects.exists() and not ItemRecebimento.objects.exists()


def test_o_material_do_pedido_com_servico_continua_recebivel(usuario):
    pedido = _com_servico()
    recebimento = preparar(pedido, usuario, {1: "10"}, nf="702")
    assert list(recebimento.itens.values_list("item__item", flat=True)) == [1]


def test_as_linhas_do_servico_trazem_o_motivo_e_ficam_fora_do_total(usuario):
    pedido = _com_servico()
    linhas = {linha.numero: linha for linha in consultas.saldos_do_pedido(pedido)}
    assert linhas[2].motivo == MOTIVO_SERVICO and linhas[1].motivo is None
    assert list(regras.sugestao_total(linhas.values())) == [linhas[1].item_id]


def _reservado(pedido, numero):
    return {linha.numero: linha for linha in consultas.saldos_do_pedido(pedido)}[numero].reservado


def _quantidades_gravadas(recebimento):
    recebimento.refresh_from_db()
    return {i.item.item: i.quantidade for i in recebimento.itens.select_related("item")}


def test_editar_so_a_observacao_mantem_o_servico_e_a_reserva(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="703")
    servico = antigo.itens.get(item__item=2)
    assert _reservado(pedido, 2) == 1
    # O formulário não oferece o serviço: o POST traz só o material.
    ok = _editar(antigo, usuario, observacao="conferida", itens=_itens(pedido, n1="10"))
    assert ok.ok
    assert _quantidades_gravadas(antigo) == {1: Decimal("10"), 2: Decimal("1")}
    assert antigo.itens.get(item__item=2).pk == servico.pk
    assert _reservado(pedido, 2) == 1
    assert antigo.versao == 2 and antigo.observacao == "conferida"
    # O serviço mantido não aparece como alterado: a alteração só guarda a versão e a NF anterior.
    alteracao = AlteracaoRecebimento.objects.get(recebimento=antigo, versao=2)
    assert alteracao.nf_anterior == ""


def test_editar_o_servico_gravado_no_post_com_a_mesma_quantidade_e_aceito(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="703")
    assert _editar(antigo, usuario, observacao="x").ok
    assert _quantidades_gravadas(antigo) == {1: Decimal("10"), 2: Decimal("1")}


def test_editar_a_quantidade_do_material_mantem_o_servico_intacto(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="703")
    assert _editar(antigo, usuario, itens=_itens(pedido, n1="25")).ok
    assert _quantidades_gravadas(antigo) == {1: Decimal("25"), 2: Decimal("1")}
    assert _reservado(pedido, 1) == 25 and _reservado(pedido, 2) == 1


def test_editar_nao_deixa_mudar_a_quantidade_do_servico_gravado(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="703")
    recusada = _editar(antigo, usuario, itens=_itens(pedido, n1="20", n2="2"))
    assert not recusada.ok and recusada.motivo == "erros"
    erro = next(e for e in recusada.erros if e.campo.startswith("item-"))
    assert "não pode mudar de quantidade" in erro.mensagem
    assert "cancele o recebimento" in erro.mensagem
    assert _quantidades_gravadas(antigo) == {1: Decimal("10"), 2: Decimal("1")}
    assert antigo.versao == 1


def test_editar_nao_aceita_servico_que_nao_estava_gravado(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10"}, nf="703")
    recusada = _editar(antigo, usuario, itens=_itens(pedido, n1="10", n2="1"))
    assert not recusada.ok and any(MOTIVO_SERVICO in e.mensagem for e in recusada.erros)
    assert _quantidades_gravadas(antigo) == {1: Decimal("10")}
    assert antigo.versao == 1


def test_editar_recebimento_antigo_so_de_servico_mantem_o_servico(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {2: "1"}, nf="706")
    ok = _editar(antigo, usuario, observacao="só serviço", itens={})
    assert ok.ok
    assert _quantidades_gravadas(antigo) == {2: Decimal("1")}
    assert antigo.observacao == "só serviço" and _reservado(pedido, 2) == 1


def test_editar_sem_nenhum_item_continua_recusado_sem_servico_gravado(usuario):
    pedido = _com_servico()
    r = preparar(pedido, usuario, {1: "10"}, nf="707")
    recusada = _editar(r, usuario, itens={})
    assert not recusada.ok and any(e.campo == "itens" for e in recusada.erros)


def test_o_reenvio_igual_da_edicao_com_servico_gravado_confirma(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="703")
    assert _editar(antigo, usuario, versao=1, itens=_itens(pedido, n1="12")).ok
    reenvio = _editar(antigo, usuario, versao=1, itens=_itens(pedido, n1="12"))
    assert reenvio.ok and reenvio.reenvio
    assert _quantidades_gravadas(antigo) == {1: Decimal("12"), 2: Decimal("1")}


def test_o_formulario_de_edicao_mostra_o_servico_gravado_sem_campo(client, usuario):
    from django.urls import reverse

    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1.5"}, nf="708")
    client.force_login(usuario)
    resposta = client.get(reverse("compras:editar_recebimento", args=[antigo.pk]))
    assert resposta.status_code == 200
    texto = resposta.text
    material, servico = (i.pk for i in pedido.itens.order_by("item"))
    assert f'id="marcar-{material}"' in texto and f'id="qtd-{material}"' in texto
    assert f'name="marcar-{servico}"' not in texto and f'name="qtd-{servico}"' not in texto
    celula = texto.split(f'id="qtd-{servico}"')[1].split("</td>")[0]
    assert "<input" not in celula
    assert "1,5" in celula  # a quantidade gravada do serviço
    assert f"Gravado quando podia ser recebido; hoje: {MOTIVO_SERVICO}. Mantido como está." in texto
    assert "Para retirar, cancele o recebimento." in texto
    assert "Indisponível: é um serviço" not in texto


def test_post_da_edicao_com_servico_gravado_so_de_material_salva(client, usuario):
    from django.urls import reverse

    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="709")
    material = pedido.itens.get(item=1).pk
    client.force_login(usuario)
    resposta = client.post(
        reverse("compras:editar_recebimento", args=[antigo.pk]),
        {
            "envio": str(antigo.envio),
            "versao": antigo.versao,
            "nf": "709",
            "data_recebimento": timezone.localdate().isoformat(),
            "observacao": "ok",
            f"marcar-{material}": "1",
            f"qtd-{material}": "10",
        },
    )
    assert resposta.status_code == 302
    assert _quantidades_gravadas(antigo) == {1: Decimal("10"), 2: Decimal("1")}


def test_post_da_edicao_com_outra_quantidade_do_servico_da_422_e_nada_muda(client, usuario):
    from django.urls import reverse

    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="710")
    material, servico = (i.pk for i in pedido.itens.order_by("item"))
    client.force_login(usuario)
    resposta = client.post(
        reverse("compras:editar_recebimento", args=[antigo.pk]),
        {
            "envio": str(antigo.envio),
            "versao": antigo.versao,
            "nf": "710",
            "data_recebimento": timezone.localdate().isoformat(),
            f"marcar-{material}": "1",
            f"qtd-{material}": "10",
            f"marcar-{servico}": "1",
            f"qtd-{servico}": "3",
        },
    )
    assert resposta.status_code == 422
    assert "não pode mudar de quantidade" in resposta.text
    assert _quantidades_gravadas(antigo) == {1: Decimal("10"), 2: Decimal("1")}
    assert antigo.versao == 1


def test_recebimento_antigo_com_servico_ainda_pode_ser_cancelado(usuario):
    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="704")
    resposta = servicos.cancelar_recebimento(antigo.pk, usuario, motivo="tinha serviço")
    assert resposta.ok
    antigo.refresh_from_db()
    assert antigo.status == Recebimento.Status.CANCELADO and antigo.chave_nf is None


def test_o_robo_continua_lancando_o_recebimento_antigo_com_servico(usuario):
    from compras import robo

    pedido = _com_servico()
    antigo = recebimento_antigo(pedido, usuario, {1: "10", 2: "1"}, nf="705")
    assert robo.motivo_de_bloqueio(antigo) == ""
    assert [i.codigo for i in robo.para_lancar(antigo).itens] == ["006.011.020", SERVICO]


@pytest.mark.parametrize("modo", ["parcial", "total"])
def test_o_formulario_nao_oferece_o_servico_e_oferece_o_material(client, usuario, modo):
    from django.urls import reverse

    pedido = _com_servico()
    client.force_login(usuario)
    resposta = client.get(reverse("compras:receber", args=[pedido.pk]), {"modo": modo})
    assert resposta.status_code == 200
    texto = resposta.text
    material, servico = (i.pk for i in pedido.itens.order_by("item"))
    assert f'id="marcar-{material}"' in texto and f'id="qtd-{material}"' in texto
    assert f'id="marcar-{servico}"' not in texto and f'id="qtd-{servico}"' not in texto
    assert "Indisponível: é um serviço: o Central não recebe serviços." in texto


# --- O item gravado que ficou indisponível é preservado na edição, não só o serviço ---------------


def _ocultar(codigo="006.011.020"):
    from catalogo.models import Material

    Material.objects.filter(codigo=codigo).update(oculto=True)


def _gravado(recebimento):
    recebimento.refresh_from_db()
    return {i.item.item: (i.pk, i.quantidade) for i in recebimento.itens.select_related("item")}


def test_editar_so_a_observacao_mantem_o_material_que_ficou_oculto(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    antes = _gravado(r)
    _ocultar()
    assert _reservado(pedido, 1) == 10
    # O formulário não oferece o item oculto: o POST não o traz.
    ok = _editar(r, usuario, observacao="conferida", itens={})
    assert ok.ok
    assert _gravado(r) == antes
    assert _reservado(pedido, 1) == 10
    assert r.versao == 2 and r.observacao == "conferida"


def test_editar_outro_material_deixa_o_oculto_intacto(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10", 2: "4"})
    oculto = _gravado(r)[1]
    _ocultar()
    assert _editar(r, usuario, itens=_itens(pedido, n2="7")).ok
    gravado = _gravado(r)
    assert gravado[1] == oculto and gravado[2][1] == Decimal("7")
    assert _reservado(pedido, 1) == 10 and _reservado(pedido, 2) == 7


def test_editar_nao_deixa_mudar_a_quantidade_do_material_oculto_gravado(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10", 2: "4"})
    antes = _gravado(r)
    _ocultar()
    recusada = _editar(r, usuario, itens=_itens(pedido, n1="12", n2="5"))
    assert not recusada.ok and recusada.motivo == "erros"
    erro = next(e for e in recusada.erros if e.campo.startswith("item-"))
    assert "está indisponível e não pode mudar de quantidade" in erro.mensagem
    assert "cancele o recebimento" in erro.mensagem
    assert _gravado(r) == antes and r.versao == 1


def test_a_mesma_quantidade_do_material_oculto_no_post_e_aceita_sem_recriar(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10", 2: "4"})
    oculto = _gravado(r)[1]
    _ocultar()
    assert _editar(r, usuario, itens=_itens(pedido, n1="10", n2="6")).ok
    assert _gravado(r)[1] == oculto and _gravado(r)[2][1] == Decimal("6")


def test_material_oculto_nao_gravado_enviado_no_post_continua_recusado(pedido, usuario):
    r = preparar(pedido, usuario, {2: "4"})
    antes = _gravado(r)
    _ocultar()
    recusada = _editar(r, usuario, itens=_itens(pedido, n1="10", n2="4"))
    assert not recusada.ok and any("oculto" in e.mensagem for e in recusada.erros)
    assert _gravado(r) == antes and r.versao == 1


def test_recebimento_cujo_unico_item_ficou_indisponivel_aceita_editar_a_observacao(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10"})
    antes = _gravado(r)
    _ocultar()
    ok = _editar(r, usuario, observacao="só ele", itens={})
    assert ok.ok and _gravado(r) == antes and r.observacao == "só ele"
    assert _reservado(pedido, 1) == 10


def test_item_gravado_que_ficou_sem_saldo_no_scpi_tambem_e_preservado(pedido, usuario):
    from compras.models import ItemPedidoCompra

    r = preparar(pedido, usuario, {2: "4"})
    antes = _gravado(r)
    ItemPedidoCompra.objects.filter(pk=item_do_pedido(pedido, 2).pk).update(saldo_scpi=0)
    assert _editar(r, usuario, observacao="x", itens={}).ok
    assert _gravado(r) == antes


def test_item_disponivel_gravado_e_desmarcado_continua_sendo_retirado(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10", 2: "4"})
    assert _editar(r, usuario, itens=_itens(pedido, n2="4")).ok
    assert set(_gravado(r)) == {2}
    assert _reservado(pedido, 1) == 0


def test_o_formulario_de_edicao_mostra_o_material_oculto_gravado_sem_campo(client, usuario):
    from django.urls import reverse

    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "12,5", 2: "4"}, nf="801")
    _ocultar()
    client.force_login(usuario)
    resposta = client.get(reverse("compras:editar_recebimento", args=[r.pk]))
    assert resposta.status_code == 200
    texto = resposta.text
    oculto, disponivel = (i.pk for i in pedido.itens.order_by("item"))
    assert f'name="marcar-{oculto}"' not in texto and f'name="qtd-{oculto}"' not in texto
    assert f'id="marcar-{disponivel}"' in texto and f'id="qtd-{disponivel}"' in texto
    celula = texto.split(f'id="qtd-{oculto}"')[1].split("</td>")[0]
    assert "<input" not in celula and "12,5" in celula
    assert (
        "Gravado quando podia ser recebido; hoje: o material está oculto no cadastro. "
        "Mantido como está. Para retirar, cancele o recebimento." in texto
    )


def test_post_da_edicao_com_outra_quantidade_do_material_oculto_da_422_e_nada_muda(client, usuario):
    from django.urls import reverse

    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="802")
    antes = _gravado(r)
    _ocultar()
    oculto, disponivel = (i.pk for i in pedido.itens.order_by("item"))
    client.force_login(usuario)
    resposta = client.post(
        reverse("compras:editar_recebimento", args=[r.pk]),
        {
            "envio": str(r.envio),
            "versao": r.versao,
            "nf": "802",
            "data_recebimento": timezone.localdate().isoformat(),
            f"marcar-{oculto}": "1",
            f"qtd-{oculto}": "3",
            f"marcar-{disponivel}": "1",
            f"qtd-{disponivel}": "4",
        },
    )
    assert resposta.status_code == 422
    assert "não pode mudar de quantidade" in resposta.text
    assert _gravado(r) == antes and r.versao == 1


# --- A corrida entre abrir a página de edição e enviá-la --------------------------------------


def _campos_escondidos(texto):
    """Os `input type=hidden` do formulário, como o navegador os reenviaria."""
    import re

    campos = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', texto))
    campos.pop("csrfmiddlewaretoken", None)
    return campos


def _abrir_e_enviar(client, recebimento, *, marcar, observacao="", antes=None, **mudar):
    """Abre a edição (GET), roda `antes()` (o que muda no meio) e envia o POST que o formulário
    gera: os campos escondidos do GET, NF, data, observação e os itens `marcar`
    ({id do item → quantidade})."""
    from django.urls import reverse

    url = reverse("compras:editar_recebimento", args=[recebimento.pk])
    aberta = client.get(url)
    assert aberta.status_code == 200
    campos = _campos_escondidos(aberta.text)
    if antes:
        antes()
    campos.update(
        nf=recebimento.nf,
        data_recebimento=recebimento.data_recebimento.isoformat(),
        observacao=observacao,
    )
    for item_id, quantidade in marcar.items():
        campos[f"marcar-{item_id}"] = "1"
        campos[f"qtd-{item_id}"] = quantidade
    return client.post(url, campos)


def test_o_formulario_de_edicao_traz_as_marcas_do_que_mostrou(client, usuario):
    from django.urls import reverse

    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="810")
    _ocultar()
    client.force_login(usuario)
    escondidos = _campos_escondidos(
        client.get(reverse("compras:editar_recebimento", args=[r.pk])).text
    )
    oculto = item_do_pedido(pedido, 1).pk
    assert escondidos["edicao_marcada"] == "1"
    assert escondidos[f"preservado-{oculto}"] == "10"
    assert not any(k.startswith("preservado-") and k != f"preservado-{oculto}" for k in escondidos)


def test_item_que_voltou_a_ser_recebivel_entre_o_get_e_o_post_nao_e_apagado(client, usuario):
    from catalogo.models import Material

    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="811")
    antes = _gravado(r)
    primeiro, segundo = item_do_pedido(pedido, 1).pk, item_do_pedido(pedido, 2).pk
    _ocultar()
    client.force_login(usuario)

    def desocultar():
        Material.objects.filter(codigo="006.011.020").update(oculto=False)

    resposta = _abrir_e_enviar(
        client, r, marcar={segundo: "4"}, observacao="nova", antes=desocultar
    )
    assert resposta.status_code == 422
    assert "voltou a poder ser recebido desde que a página abriu" in resposta.text
    assert _gravado(r) == antes and r.versao == 1 and r.observacao == ""
    assert _reservado(pedido, 1) == 10
    # A recusa o mostra editável, marcado e com a quantidade gravada.
    assert f'id="marcar-{primeiro}"' in resposta.text
    marca = resposta.text.split(f'id="marcar-{primeiro}"')[1].split(">")[0]
    assert " checked" in marca
    campo = resposta.text.split(f'id="qtd-{primeiro}"')[1].split(">")[0]
    assert 'value="10"' in campo
    # Confirmar com o item marcado salva.
    de_novo = _abrir_e_enviar(client, r, marcar={primeiro: "10", segundo: "4"}, observacao="nova")
    assert de_novo.status_code == 302
    assert _gravado(r)[1][1] == Decimal("10") and r.observacao == "nova" and r.versao == 2


def test_item_que_ficou_indisponivel_entre_o_get_e_o_post_nao_e_retirado_em_silencio(
    client, usuario
):
    from compras.models import ItemPedidoCompra

    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="812")
    antes = _gravado(r)
    primeiro, segundo = item_do_pedido(pedido, 1).pk, item_do_pedido(pedido, 2).pk
    client.force_login(usuario)

    def sem_saldo():
        ItemPedidoCompra.objects.filter(pk=primeiro).update(saldo_scpi=0)

    # A pessoa o desmarcou (para retirar) com o formulário aberto.
    resposta = _abrir_e_enviar(client, r, marcar={segundo: "4"}, antes=sem_saldo)
    assert resposta.status_code == 422
    assert "ficou indisponível desde que a página abriu" in resposta.text
    assert "cancele o recebimento" in resposta.text
    assert _gravado(r) == antes and r.versao == 1
    assert _reservado(pedido, 1) == 10


@pytest.mark.parametrize("com_oculto", [True, False])
def test_sem_mudanca_entre_o_get_e_o_post_editar_a_observacao_salva(client, usuario, com_oculto):
    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="813")
    antes = _gravado(r)
    primeiro, segundo = item_do_pedido(pedido, 1).pk, item_do_pedido(pedido, 2).pk
    if com_oculto:
        _ocultar()
    client.force_login(usuario)
    marcar = {segundo: "4"} if com_oculto else {primeiro: "10", segundo: "4"}
    resposta = _abrir_e_enviar(client, r, marcar=marcar, observacao="só a observação")
    assert resposta.status_code == 302
    r.refresh_from_db()
    assert r.observacao == "só a observação" and r.versao == 2
    assert {n: q for n, (_, q) in _gravado(r).items()} == {n: q for n, (_, q) in antes.items()}
    if com_oculto:
        assert _gravado(r)[1] == antes[1]  # o oculto: a mesma linha


def test_item_disponivel_desmarcado_sem_mudanca_continua_sendo_retirado_pelo_formulario(
    client, usuario
):
    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="814")
    segundo = item_do_pedido(pedido, 2).pk
    client.force_login(usuario)
    assert _abrir_e_enviar(client, r, marcar={segundo: "4"}).status_code == 302
    assert set(_gravado(r)) == {2} and _reservado(pedido, 1) == 0


# --- Com item preservado, a NF e a data não mudam pela edição ---------------------------------

MENSAGEM_NF_E_DATA = "a NF e a data não mudam pela edição"


def test_com_material_oculto_preservado_trocar_a_nf_e_recusado_e_nada_muda(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="820")
    antes = _gravado(r)
    _ocultar()
    recusada = _editar(r, usuario, nf="821", itens=_itens(pedido, n2="4"))
    assert not recusada.ok and recusada.motivo == "erros"
    assert [(e.campo, MENSAGEM_NF_E_DATA in e.mensagem) for e in recusada.erros] == [("nf", True)]
    r.refresh_from_db()
    assert (r.nf, r.versao) == ("820", 1) and r.chave_nf.endswith(":820")
    assert _gravado(r) == antes


def test_com_material_oculto_preservado_trocar_a_data_e_recusado_e_nada_muda(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="822")
    antes = _gravado(r)
    _ocultar()
    outra = r.data_recebimento - timedelta(days=1)
    recusada = _editar(r, usuario, data_recebimento=outra, itens=_itens(pedido, n2="4"))
    assert not recusada.ok
    assert [e.campo for e in recusada.erros] == ["data_recebimento"]
    assert MENSAGEM_NF_E_DATA in recusada.erros[0].mensagem
    r.refresh_from_db()
    assert r.data_recebimento == timezone.localdate() and r.versao == 1
    assert _gravado(r) == antes


def test_com_material_oculto_preservado_a_mesma_nf_com_zeros_a_esquerda_e_a_observacao_salvam(
    pedido, usuario
):
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="823")
    _ocultar()
    ok = _editar(r, usuario, nf="000823", observacao="nova", itens=_itens(pedido, n2="6"))
    assert ok.ok
    r.refresh_from_db()
    assert (r.nf, r.observacao, r.versao) == ("823", "nova", 2)


def test_sem_item_preservado_trocar_a_nf_e_a_data_continua_funcionando(pedido, usuario):
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="824")
    ontem = r.data_recebimento - timedelta(days=1)
    assert _editar(r, usuario, nf="825", data_recebimento=ontem, itens=_itens(pedido, n1="10")).ok
    r.refresh_from_db()
    assert (r.nf, r.data_recebimento, r.versao) == ("825", ontem, 2)


def test_o_formulario_com_item_preservado_mostra_a_dica_da_nf_e_da_data(client, usuario):
    from django.urls import reverse

    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="826")
    client.force_login(usuario)
    url = reverse("compras:editar_recebimento", args=[r.pk])
    assert 'id="dica-edicao-nf"' not in client.get(url).text
    _ocultar()
    texto = client.get(url).text
    assert 'id="dica-edicao-nf"' in texto and 'id="dica-edicao-data"' in texto
    assert 'name="nf"' in texto and 'name="data_recebimento"' in texto
    assert "disabled" not in texto.split('name="nf"')[1].split(">")[0]


def test_post_da_edicao_com_item_preservado_e_outra_nf_da_422_e_nada_muda(client, usuario):
    pedido = pedido_padrao()
    r = preparar(pedido, usuario, {1: "10", 2: "4"}, nf="827")
    antes = _gravado(r)
    segundo = item_do_pedido(pedido, 2).pk
    _ocultar()
    client.force_login(usuario)

    def trocar_a_nf():
        r.nf = "828"  # o formulário abre com 827 e a pessoa digita outra

    resposta = _abrir_e_enviar(client, r, marcar={segundo: "4"}, antes=trocar_a_nf)
    assert resposta.status_code == 422 and MENSAGEM_NF_E_DATA in resposta.text
    r.refresh_from_db()
    assert r.nf == "827" and r.versao == 1 and _gravado(r) == antes
