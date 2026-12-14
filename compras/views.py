"""As telas das compras (spec 014): a lista de pedidos, o pedido, o recebimento e as ações.

A view só lê e chama `compras.servicos`, a porta única de gravação. Quem abre é decidido pela
tabela de rotas (`contas.acesso.REGRAS_POR_ROTA`, permissão `contas.receber_compras`).
"""

import re
from dataclasses import dataclass
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Exists, OuterRef, Q
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from catalogo.models import Importacao, Material
from compras import consultas, historico, regras, servicos
from compras import situacao as situacao_pedido
from compras.forms import FormularioCancelamento, FormularioRecebimento
from compras.models import (
    EntradaForaDoCentral,
    ItemPedidoCompra,
    PedidoCompra,
    Recebimento,
    TravaPedido,
)
from interface.templatetags.interface_extras import quantidade
from pedidos.models import ExecucaoRobo
from pedidos.regras import norm_u, qtd_br

POR_PAGINA = 50
RE_NUMERO_PEDIDO = re.compile(r"^(\d{1,5})(?:/(\d{2}))?$")
ABERTOS = consultas.ABERTOS
# Os filtros da lista (spec 016, research R3). Os três primeiros mantêm o valor de antes, para os
# links antigos; "" (Com saldo) é o padrão e não muda (SC-006).
FILTROS = [
    ("", "Com saldo"),
    ("aberto", "Com recebimento aberto"),
    ("travados", "Travados"),
    ("concluidos", "Concluídos"),
    ("anulados", "Anulados ou excluídos"),
    ("outras", "Outras situações finais"),
    ("todos", "Todos"),
]
ROTULOS_FILTRO = dict(FILTROS)
FILTROS_POR_SITUACAO = ("concluidos", "anulados", "outras")
TODOS_EXERCICIOS = "todos"


def _busca(consulta, texto: str):
    """Número do pedido, fornecedor (código exato ou parte do nome), código do material (parte) e,
    se o termo for só dígitos, a NF dos recebimentos (qualquer estado) e das entradas de fora
    ligadas ao pedido, por igualdade sem os zeros à esquerda (spec 016, research R4)."""
    texto = texto.strip()
    if not texto:
        return consulta
    condicao = Q(fornecedor_codigo__iexact=texto) | Q(fornecedor_nome__icontains=texto)
    condicao |= Q(itens__codigo__icontains=texto)
    casou = RE_NUMERO_PEDIDO.match(texto)
    if casou:
        numero = Q(numero=int(casou.group(1)))
        if casou.group(2):
            numero &= Q(ano=2000 + int(casou.group(2)))
        condicao |= numero
    sem_espacos = texto.replace(" ", "")
    nf = sem_espacos.lstrip("0")
    if sem_espacos.isdigit() and nf:
        condicao |= Q(Exists(Recebimento.objects.filter(pedido=OuterRef("pk"), nf=nf)))
        condicao |= Q(
            Exists(EntradaForaDoCentral.objects.filter(pedido=OuterRef("pk"), requisicao__nf=nf))
        )
    return consulta.filter(condicao).distinct()


def _exercicio(valor: str | None, atual: int) -> int | None:
    """O exercício da lista: o ano pedido, `None` em "Todos os exercícios"; o valor que não é
    um ano volta ao corrente (spec 016, research R5)."""
    if valor == TODOS_EXERCICIOS:
        return None
    # Só os dígitos ASCII: `isdigit()` aceita "²", que o `int` recusa.
    if valor and re.fullmatch(r"[0-9]{4}", valor) and 2000 <= int(valor) <= 2100:
        return int(valor)
    return atual


def _consulta_base(exercicio: int | None, busca: str):
    abertos = Recebimento.objects.filter(pedido=OuterRef("pk"), status__in=ABERTOS)
    travas = TravaPedido.objects.filter(pedido=OuterRef("pk"), destravada_em__isnull=True)
    # O pedido só de serviços fica de fora da lista, salvo com pendência: uma trava aberta ou um
    # recebimento aberto (preparado antes de a regra existir) precisa continuar achável. Os mistos
    # continuam na lista, mesmo quando a busca encontra apenas o serviço.
    itens = ItemPedidoCompra.objects.filter(pedido=OuterRef("pk"))
    materiais = itens.exclude(codigo__startswith=regras.PREFIXO_SERVICO)
    consulta = PedidoCompra.objects.select_related("atualizado_por").filter(
        Exists(materiais) | ~Exists(itens) | Exists(abertos) | Exists(travas)
    )
    if exercicio is not None:
        consulta = consulta.filter(exercicio=exercicio)
    consulta = consulta.annotate(tem_aberto=Exists(abertos), tem_trava=Exists(travas))
    return _busca(consulta, busca)


def _com_saldo(consulta):
    """O filtro padrão, como antes da spec 016 (SC-006): item com controle por quantidade,
    saldo > 0, presente e com o código no cadastro, visível; ou um recebimento aberto. A conta não
    tira o serviço (`800.`): é a do `situacao._tem_saldo_q`, a da coluna Situação, e não a da
    `regras.disponibilidade`, que recusa o serviço no recebimento. Assim o pedido só de serviços que
    a lista deixa passar por uma pendência também entra aqui quando tem serviço `Q` com saldo."""
    com_saldo = ItemPedidoCompra.objects.filter(
        pedido=OuterRef("pk"),
        controle="Q",
        saldo_scpi__gt=0,
        ausente_desde__isnull=True,
    ).filter(Exists(Material.objects.filter(codigo=OuterRef("codigo"), oculto=False)))
    return consulta.annotate(tem_saldo=Exists(com_saldo)).filter(
        Q(tem_aberto=True) | Q(tem_saldo=True, ausente_desde__isnull=True)
    )


ORDEM = ("-ano", "-numero", "-exercicio")


def filtrar(consulta, filtro: str):
    """A consulta (ou a lista, nos filtros por situação) dos pedidos do filtro. Os filtros por
    situação pré-selecionam em SQL e decidem pela regra pura (research R2)."""
    if filtro == "aberto":
        return consulta.filter(tem_aberto=True).order_by(*ORDEM)
    if filtro == "travados":
        return consulta.filter(tem_trava=True).order_by(*ORDEM)
    if filtro == "todos":
        return consulta.order_by(*ORDEM)
    if filtro in FILTROS_POR_SITUACAO:
        candidatos = list(consultas.preselecao_situacao(consulta).order_by(*ORDEM))
        situacoes = consultas.situacoes_dos_pedidos(candidatos)
        return [p for p in candidatos if situacao_pedido.no_filtro(situacoes[p.pk], filtro)]
    return _com_saldo(consulta).order_by(*ORDEM)


def _query(**valores) -> str:
    return urlencode({k: v for k, v in valores.items() if v not in ("", None)})


@login_required
def pedidos(request):
    """Os pedidos de compra, por situação, exercício e busca (spec 016, contrato da lista)."""
    atual = timezone.localdate().year
    exercicio = _exercicio(request.GET.get("exercicio"), atual)
    exercicio_param = TODOS_EXERCICIOS if exercicio is None else str(exercicio)
    filtro = request.GET.get("filtro", "")
    if filtro not in ROTULOS_FILTRO:
        filtro = ""
    busca = request.GET.get("q", "").strip()
    consulta = _consulta_base(exercicio, busca)
    pagina = Paginator(filtrar(consulta, filtro), POR_PAGINA).get_page(request.GET.get("pagina"))
    lista = list(pagina.object_list)
    situacoes = consultas.situacoes_dos_pedidos(lista)
    estados = consultas.estados_dos_pedidos(lista)
    ultimas = consultas.ultima_entrega([p.pk for p in lista])
    for pedido in lista:
        pedido.situacao = situacoes[pedido.pk]
        pedido.estado = estados[pedido.pk]
        pedido.estado_texto = consultas.ESTADOS[pedido.estado]
        pedido.ultima_entrega = ultimas.get(pedido.pk)
    pagina.object_list = lista
    vazio = None
    if not lista and filtro != "todos":
        vazio = {"total_todos": consulta.count()}
        vazio["link_todos"] = _query(q=busca, exercicio=exercicio_param, filtro="todos")
    elif not lista and exercicio is not None:
        vazio = {"total_todos": 0}
    if vazio is not None and exercicio is not None:
        vazio["link_exercicios"] = _query(q=busca, exercicio=TODOS_EXERCICIOS, filtro="todos")
    exercicios = sorted(
        set(PedidoCompra.objects.values_list("exercicio", flat=True).distinct()) | {atual},
        reverse=True,
    )
    return render(
        request,
        "compras/pedidos.html",
        {
            "pagina": pagina,
            "busca": busca,
            "filtro": filtro,
            "filtro_rotulo": ROTULOS_FILTRO[filtro],
            "filtros": [
                (valor, rotulo, _query(q=busca, exercicio=exercicio_param, filtro=valor))
                for valor, rotulo in FILTROS
            ],
            "exercicio": exercicio_param,
            "exercicio_ano": exercicio,
            "exercicios": exercicios,
            "todos_exercicios": exercicio is None,
            "modo_filtrado": consultas.modo_do_exercicio(exercicio or atual)
            == situacao_pedido.FILTRADO,
            "vazio": vazio,
            "ultima_importacao": consultas.ultima_importacao_pedidos(exercicio or atual),
        },
    )


def _pedido_com_saldos(pk: int, *, ignorar: int | None = None):
    pedido = get_object_or_404(PedidoCompra.objects.select_related("atualizado_por"), pk=pk)
    linhas = consultas.saldos_do_pedido(pedido, ignorar=ignorar)
    estado = consultas.estado_do_pedido(pedido, linhas)
    return pedido, linhas, estado


@login_required
@never_cache
@require_GET
def pedido_historico(request, pk):
    """O bloco seguinte da linha do tempo (spec 016, contrato `linha-do-tempo.md`): até 100
    eventos abaixo do cursor assinado e, se houver mais, o botão do próximo bloco."""
    pedido = get_object_or_404(PedidoCompra, pk=pk)
    try:
        antes = historico.ler_cursor(request.GET.get("antes", ""))
    except ValueError:
        return HttpResponseBadRequest("Cursor inválido.")
    eventos, proximo = consultas.eventos_do_pedido(pedido, antes)
    return render(
        request,
        "compras/_linha_do_tempo.html",
        {
            "pedido": pedido,
            "eventos": eventos,
            "cursor": historico.cursor(proximo) if proximo else None,
        },
    )


def _ressalvas_da_conclusao(linhas, situacao) -> list[str]:
    """O que a conclusão do topo não prova, uma frase por ressalva que se aplica: a conclusão vale
    pelo "nada a entregar" do SCPI nos itens por quantidade, não por tudo o que foi pedido."""
    ressalvas = []
    anulados = sum(1 for linha in linhas if linha.item.anulado > 0)
    if anulados:
        rotulo = "item" if anulados == 1 else "itens"
        ressalvas.append(
            f"Parte do pedido foi anulada: {anulados} {rotulo} com quantidade anulada."
        )
    materiais = [linha.item for linha in linhas if not linha.eh_servico]
    if any(i.controle != regras.CONTROLE_QUANTIDADE for i in materiais):
        ressalvas.append("Os itens controlados por valor não entram nesta conclusão.")
    if situacao.deduzida:
        ressalvas.append(
            "Vale só para as linhas que o Central conhece: o relatório do SCPI pode omitir "
            "itens que o Central nunca viu."
        )
    return ressalvas


@dataclass(frozen=True)
class Nota:
    """Uma nota de segunda linha de uma célula de valor. `str(nota)` é o texto puro (o da
    `data-dica`); o código, quando há, vai à parte para o `cel-sub` visível o mostrar em `.mono`."""

    id: str
    texto: str
    codigo: str = ""

    def __str__(self) -> str:
        return f"{self.texto} {self.codigo}" if self.codigo else self.texto


def _notas_dos_valores(dados) -> dict[str, list[Nota]]:
    """As notas de segunda linha das células de valores do item, por coluna. A tabela as mostra na
    `data-dica` (`dica.js`) e, para o leitor de tela, no `_notas_valor.html` (cada uma com um `id`,
    que o `dica-valor` aponta por `aria-describedby`); até 1024px elas aparecem como `cel-sub`."""
    item, resumo, estoque = dados["item"], dados["resumo"], dados["estoque"]
    notas: dict[str, list[Nota]] = {"pedido": [], "ja_entrou": [], "estoque": [], "recebido": []}

    def nota(coluna: str, texto: str, codigo: str = "") -> None:
        notas[coluna].append(
            Nota(f"nota-{item.item}-{coluna}-{len(notas[coluna]) + 1}", texto, codigo)
        )

    if item.anulado:
        nota(
            "pedido", f"{quantidade(item.anulado)} {'anulado' if item.anulado == 1 else 'anulados'}"
        )
    if item.pedida:
        nota("pedido", f"subpedido {quantidade(item.pedida)}")
    if dados["ausente"] and dados["posicao_em"]:
        nota("ja_entrou", f"posição de {timezone.localtime(dados['posicao_em']):%d/%m/%Y}")
    if estoque.disponivel:
        if dados["estoque_data_propria"]:
            nota("estoque", f"estoque de {timezone.localtime(estoque.em):%d/%m}")
        if estoque.consultado != item.codigo:
            nota("estoque", "estoque pelo código", estoque.consultado)
    # A última entrega é a do item (`ResumoItem.ultima_entrada`): vem também da entrada de fora do
    # Central atribuída a ele, então a nota fica no Recebido mesmo quando o Central recebeu 0.
    if dados["por_quantidade"] and resumo.ultima_entrada:
        nota("recebido", f"Última entrega do item em {resumo.ultima_entrada:%d/%m/%Y}")
    return notas


@login_required
@never_cache
def pedido(request, pk):
    """O pedido em qualquer situação e exercício (spec 016, contrato da página): o cabeçalho com a
    situação, os itens com o recebido, a última entrada e o estoque de hoje, as entregas e as
    diferenças para o SCPI. Receber só onde a spec 014 já deixava."""
    pedido, linhas, estado = _pedido_com_saldos(pk)
    situacao = consultas.situacoes_dos_pedidos([pedido])[pedido.pk]
    montagem = consultas.entregas_do_pedido(pedido, [linha.item for linha in linhas])
    estoques = consultas.estoque_dos_itens([linha.item.codigo for linha in linhas])
    itens = [
        {
            "linha": linha,
            "item": linha.item,
            "resumo": montagem.resumo[linha.item.pk],
            "estoque": estoques[norm_u(linha.item.codigo)],
            "por_quantidade": linha.item.controle == regras.CONTROLE_QUANTIDADE,
            "ausente": linha.item.ausente_desde_id is not None,
        }
        for linha in linhas
    ]
    ausentes_em = {
        imp.pk: imp.inicio
        for imp in Importacao.objects.filter(
            pk__in={i.ausente_desde_id for i in pedido.itens.all()} | {pedido.ausente_desde_id}
        )
    }
    eventos, proximo = consultas.eventos_do_pedido(pedido)
    ultima_importacao = consultas.ultima_importacao_pedidos(pedido.exercicio)
    # A data dos números de cada item: a última importação (presente) ou a última antes do sumiço.
    # Com o pedido inteiro ausente, os números de todos os itens são os da última posição do pedido.
    posicoes = consultas.posicoes_antes(pedido.exercicio, ausentes_em)
    pedido_ausente = pedido.ausente_desde_id is not None
    ausente_do_pedido_em = ausentes_em.get(pedido.ausente_desde_id)
    # A última posição do pedido ausente é a importação que o trouxe pela última vez: quem some só
    # ganha `ausente_desde`, e o `atualizado_por` fica na última em que ele veio.
    posicao_do_pedido = None
    if pedido_ausente:
        posicao_do_pedido = (
            pedido.atualizado_por.inicio
            if pedido.atualizado_por_id
            else posicoes.get(pedido.ausente_desde_id)
        )
    for dados in itens:
        sumiu = dados["item"].ausente_desde_id
        dados["ausente_em"] = ausentes_em.get(sumiu)
        if sumiu is not None:
            dados["posicao_em"] = posicoes.get(sumiu)
        elif pedido_ausente:
            dados["posicao_em"] = posicao_do_pedido
        else:
            dados["posicao_em"] = ultima_importacao.inicio if ultima_importacao else None
        # No balanço, o item (ou o pedido) fora do relatório vale pela última posição: não conta
        # no saldo a entregar nem no livre para receber.
        dados["fora"] = sumiu is not None or pedido_ausente
        dados["fora_desde"] = dados["ausente_em"] or ausente_do_pedido_em
    # Os materiais na ordem do SCPI e os serviços (código `800.`) à parte: só no SCPI. O serviço
    # ausente continua na lista e em K, com a nota de ausente, como o material.
    materiais = [d for d in itens if not d["linha"].eh_servico]
    servicos_do_pedido = [d for d in itens if d["linha"].eh_servico]
    so_servicos = not materiais and bool(servicos_do_pedido)
    todos_recebimentos = list(pedido.recebimentos.select_related("preparado_por"))
    abertos = [r for r in todos_recebimentos if r.status in ABERTOS]
    cancelados = [r for r in todos_recebimentos if r.status == Recebimento.Status.CANCELADO]
    ultima_entrega = montagem.entregas[0].data if montagem.entregas else None
    # Só os materiais: o serviço (`800.`) nunca abre o recebimento, mesmo com cadastro e saldo.
    pode_receber = estado in ("disponivel", "precisa_conferencia") and any(
        d["linha"].motivo is None and d["linha"].saldo_livre > 0 for d in materiais
    )
    recusa = consultas.recusa_do_pedido(estado)
    travas = consultas.travas_abertas(pedido)
    # A resposta do estado, num bloco só: a trava aberta vence tudo (mesmo com o pedido ausente).
    if travas:
        resposta = "travado"
    elif situacao_pedido.no_filtro(situacao, "concluidos"):
        resposta = "concluido"
    elif recusa:
        resposta = "atencao"
    elif so_servicos:
        resposta = "servicos"
    else:
        resposta = None
    # As diferenças para o SCPI são as de todos os itens, serviços incluídos: o cartão mostra o
    # que o SCPI tem e o Central não, e o serviço só existe no SCPI.
    diferencas_item = [d for d in itens if d["resumo"].diferenca_scpi]
    diferencas_codigo = [c for c in montagem.diferencas_codigo if c.diferenca]
    entradas_fora = list(pedido.entradas_fora_do_central.select_related("requisicao"))
    # A data do estoque vai no cabeçalho da coluna quando é a mesma em todos os materiais (a
    # importação do estoque substitui todos os saldos); por linha, só a que difere dela.
    datas_estoque = {
        timezone.localtime(d["estoque"].em).date() for d in materiais if d["estoque"].disponivel
    }
    estoque_em = next(iter(datas_estoque)) if len(datas_estoque) == 1 else None
    for dados in materiais:
        estoque = dados["estoque"]
        dados["estoque_data_propria"] = estoque.disponivel and (
            estoque_em is None or timezone.localtime(estoque.em).date() != estoque_em
        )
        dados["notas"] = _notas_dos_valores(dados)
    return render(
        request,
        "compras/pedido.html",
        {
            "pedido": pedido,
            "linhas": linhas,
            "itens": itens,
            "materiais": materiais,
            "servicos": servicos_do_pedido,
            "estado": estado,
            "estado_texto": consultas.ESTADOS[estado],
            "situacao": situacao,
            "ausente_em": ausentes_em.get(pedido.ausente_desde_id),
            "entregas": montagem.entregas,
            "ultima_entrega": ultima_entrega,
            "diferencas_item": diferencas_item,
            "diferencas_codigo": diferencas_codigo,
            "com_diferenca": bool(diferencas_item or diferencas_codigo),
            "recusa": recusa,
            "resposta": resposta,
            "balanco": consultas.balanco_do_pedido(itens, abertos, ultima_entrega, pode_receber),
            "posicao_do_pedido": posicao_do_pedido,
            "recebimentos_abertos": abertos,
            "recebimentos_cancelados": cancelados,
            "travas": travas,
            "robo_rodando": bool(travas)
            and request.user.has_perm("contas.operar_automacoes")
            and ExecucaoRobo.em_andamento().exists(),
            "entradas_fora": entradas_fora,
            "ultima_importacao": ultima_importacao,
            "eventos": eventos,
            "cursor": historico.cursor(proximo) if proximo else None,
            "inicio_historico": consultas.inicio_do_historico(),
            "pode_receber": pode_receber,
            "estoque_em": estoque_em,
            "concluido": resposta == "concluido",
            "ressalvas_conclusao": _ressalvas_da_conclusao(linhas, situacao)
            if resposta == "concluido"
            else [],
        },
    )


def _contexto_formulario(
    pedido, linhas, estado, formulario, *, erros=(), recebimento=None, modo=""
):
    total_modo = modo == "total" and recebimento is None and bool(regras.sugestao_total(linhas))
    por_campo = {}
    for erro in erros:
        por_campo.setdefault(erro.campo, []).append(erro.mensagem)
    return {
        "pedido": pedido,
        "linhas": linhas,
        "estado": estado,
        "estado_texto": consultas.ESTADOS[estado],
        "recusa": consultas.recusa_do_pedido(estado),
        "formulario": formulario,
        "erros": list(erros),
        "erros_por_campo": por_campo,
        "recebimento": recebimento,
        # Na edição, o item que o recebimento já tinha e que hoje está indisponível (`motivo`):
        # mostrado como está, sem campo.
        "itens_preservados": {
            item_id: gravado.quantidade
            for item_id, gravado in servicos.itens_preservados_na_edicao(
                recebimento, linhas
            ).items()
        }
        if recebimento is not None
        else {},
        "modo": modo,
        # O modo "total" tem os controles de travar e voltar; ele abre travado só quando o
        # formulário é exatamente o total (uma recusa com quantidade editada abre livre, com o
        # "Voltar ao total" disponível). `total_sugerido` é o que "voltar" restaura.
        "total_modo": total_modo,
        "total_travado": total_modo and formulario.eh_o_total(linhas),
        "total_sugerido": {
            item_id: qtd_br(livre) for item_id, livre in regras.sugestao_total(linhas).items()
        }
        if total_modo
        else {},
        "hoje": timezone.localdate(),
    }


def _itens_do_post(formulario: FormularioRecebimento) -> dict[int, str]:
    return dict(formulario.marcados)


@login_required
@never_cache
def receber(request, pk):
    pedido, linhas, estado = _pedido_com_saldos(pk)
    modo = request.GET.get("modo", "parcial")
    modo = "total" if modo == "total" else "parcial"
    if request.method == "POST":
        formulario = FormularioRecebimento.do_post(request.POST, linhas)
        resposta = servicos.preparar_recebimento(
            pedido.pk,
            request.user,
            envio=formulario.envio,
            nf=formulario.nf,
            data_recebimento=formulario.data_recebimento,
            observacao=formulario.observacao,
            itens=_itens_do_post(formulario),
        )
        if resposta.ok:
            messages.success(request, resposta.mensagem)
            return redirect("compras:recebimento", pk=resposta.recebimento.pk)
        if resposta.divergente:
            messages.error(request, resposta.mensagem)
            return redirect("compras:recebimento", pk=resposta.recebimento.pk)
        if resposta.motivo == "nao_encontrado":
            raise Http404
        pedido, linhas, estado = _pedido_com_saldos(pk)
        contexto = _contexto_formulario(
            pedido, linhas, estado, formulario, erros=resposta.erros, modo=modo
        )
        return render(request, "compras/receber.html", contexto, status=422)
    formulario = FormularioRecebimento.novo(modo, linhas)
    return render(
        request,
        "compras/receber.html",
        _contexto_formulario(pedido, linhas, estado, formulario, modo=modo),
    )


@login_required
@never_cache
def recebimento(request, pk):
    recebimento = get_object_or_404(
        Recebimento.objects.select_related("pedido", "preparado_por", "alterado_por"), pk=pk
    )
    itens = recebimento.itens.select_related("item")
    pode_alterar = (
        recebimento.status in servicos.ABERTOS_PARA_EDITAR
        and not servicos.tem_tentativa(recebimento)
    )
    return render(
        request,
        "compras/recebimento.html",
        {
            "recebimento": recebimento,
            "pedido": recebimento.pedido,
            "itens": itens,
            "pode_alterar": pode_alterar,
        },
    )


def _marcar_o_que_voltou_a_ser_recebivel(formulario, recebimento, linhas) -> None:
    """Na recusa da edição, o item que a página mostrou sem campo e que hoje pode ser recebido
    reaparece editável, marcado e com a quantidade gravada: para salvar de novo basta confirmar."""
    preservados = servicos.itens_preservados_na_edicao(recebimento, linhas)
    for gravado in recebimento.itens.all():
        item_id = gravado.item_id
        if (
            item_id in formulario.preservados_mostrados
            and item_id not in preservados
            and item_id not in formulario.marcados
        ):
            formulario.marcados[item_id] = formulario.quantidades[item_id] = qtd_br(
                gravado.quantidade
            )


@login_required
@never_cache
def editar_recebimento(request, pk):
    recebimento = get_object_or_404(Recebimento.objects.select_related("pedido"), pk=pk)
    pedido, linhas, estado = _pedido_com_saldos(recebimento.pedido_id, ignorar=recebimento.pk)
    if request.method == "POST":
        formulario = FormularioRecebimento.do_post(request.POST, linhas)
        resposta = servicos.editar_recebimento(
            recebimento.pk,
            request.user,
            versao=formulario.versao if formulario.versao is not None else -1,
            nf=formulario.nf,
            data_recebimento=formulario.data_recebimento,
            observacao=formulario.observacao,
            itens=_itens_do_post(formulario),
            edicao_marcada=formulario.edicao_marcada,
            preservados_mostrados=formulario.preservados_mostrados,
        )
        if resposta.ok:
            messages.success(request, resposta.mensagem)
            return redirect("compras:recebimento", pk=recebimento.pk)
        if resposta.motivo in ("tentativa", "estado", "versao"):
            messages.error(request, resposta.mensagem)
            return redirect("compras:recebimento", pk=recebimento.pk)
        pedido, linhas, estado = _pedido_com_saldos(pedido.pk, ignorar=recebimento.pk)
        _marcar_o_que_voltou_a_ser_recebivel(formulario, recebimento, linhas)
        contexto = _contexto_formulario(
            pedido, linhas, estado, formulario, erros=resposta.erros, recebimento=recebimento
        )
        return render(request, "compras/receber.html", contexto, status=422)
    if recebimento.status not in servicos.ABERTOS_PARA_EDITAR or servicos.tem_tentativa(
        recebimento
    ):
        messages.error(request, servicos.MENSAGEM_TENTATIVA)
        return redirect("compras:recebimento", pk=recebimento.pk)
    formulario = FormularioRecebimento.de(recebimento)
    return render(
        request,
        "compras/receber.html",
        _contexto_formulario(pedido, linhas, estado, formulario, recebimento=recebimento),
    )


@login_required
@require_POST
def cancelar_recebimento(request, pk):
    recebimento = get_object_or_404(Recebimento, pk=pk)
    formulario = FormularioCancelamento.do_post(request.POST)
    if not formulario.confirmado:
        messages.error(request, "Confirme o cancelamento antes de continuar.")
        return redirect("compras:recebimento", pk=recebimento.pk)
    resposta = servicos.cancelar_recebimento(recebimento.pk, request.user, motivo=formulario.motivo)
    (messages.success if resposta.ok else messages.error)(request, resposta.mensagem)
    return redirect("compras:recebimento", pk=recebimento.pk)
