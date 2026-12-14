"""Consultas das compras (spec 014): saldos, reservas e estado do pedido. Só leem."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import CharField, Count, Exists, F, OuterRef, Q, Subquery, Value, Window
from django.db.models.functions import Coalesce, Lag
from django.utils import timezone

from catalogo.models import Importacao, Material
from compras import regras
from compras.models import (
    ConferenciaRecebimento,
    ItemPedidoCompra,
    ItemRecebimento,
    PedidoCompra,
    Recebimento,
    TravaPedido,
)
from pedidos.regras import norm_u

ESTADOS = {
    "disponivel": "Disponível",
    "travado": "Travado",
    "precisa_conferencia": "Precisa de conferência",
    "ausente": "Ausente da última importação",
    "fora_do_exercicio": "De outro exercício",
}


def ultima_importacao_pedidos(exercicio: int | None = None) -> Importacao | None:
    """A última importação de pedidos de compra que deu certo. Com `exercicio`, só as desse
    exercício: uma importação de outro (um CSV de outro ano) não atualiza o saldo dos pedidos
    deste e não pode liberar as reservas dele. As de antes do registro do exercício (sem ele)
    valem para qualquer um."""
    importacoes = Importacao.objects.filter(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA, situacao=Importacao.Situacao.SUCESSO
    )
    if exercicio is not None:
        importacoes = importacoes.filter(Q(exercicio=exercicio) | Q(exercicio__isnull=True))
    return importacoes.order_by("-inicio").first()


def posicoes_antes(exercicio: int, sumicos: dict[int, object]) -> dict[int, object]:
    """A data da última posição de quem sumiu (spec 016, FR-007): para cada importação que marcou
    um item ausente ({id da importação → início}), o início da última importação de pedidos
    bem-sucedida do exercício antes dela, que é a dos números preservados. Sem nenhuma, ou se a
    anterior não registrou o exercício, fica de fora."""
    importacoes = Importacao.objects.filter(
        tipo=Importacao.Tipo.PEDIDOS_COMPRA, situacao=Importacao.Situacao.SUCESSO
    ).filter(Q(exercicio=exercicio) | Q(exercicio__isnull=True))
    posicoes = {}
    for pk, inicio in sumicos.items():
        anterior = importacoes.filter(inicio__lt=inicio).order_by("-inicio").first()
        # A de antes do registro do exercício (sem ele) pode ser de outro ano: sem a
        # correspondência provada, a data fica de fora.
        if anterior is not None and anterior.exercicio is not None:
            posicoes[pk] = anterior.inicio
    return posicoes


def reservado_por_item(
    pedido: PedidoCompra, *, ignorar: int | None = None
) -> dict[int, list[Decimal]]:
    """As quantidades que cada item do pedido tem reservadas (R5), uma consulta por tabela:
    {id do item → lista de quantidades}. Cancelado não reserva; lançado reserva até uma importação
    começada depois do `visivel_desde`. `ignorar` é o id de um recebimento que não conta (o que
    está sendo editado)."""
    ultima = ultima_importacao_pedidos(pedido.exercicio)
    inicio = ultima.inicio if ultima else None
    reservado: dict[int, list[Decimal]] = defaultdict(list)
    linhas = ItemRecebimento.objects.filter(recebimento__pedido=pedido).select_related(
        "recebimento"
    )
    if ignorar is not None:
        linhas = linhas.exclude(recebimento_id=ignorar)
    for linha in linhas:
        recebimento = linha.recebimento
        if regras.reserva_de(
            recebimento.status,
            visivel_desde=recebimento.visivel_desde,
            inicio_ultima_importacao=inicio,
        ):
            reservado[linha.item_id].append(linha.quantidade)
    _reserva_das_entradas_fora_do_central(pedido, inicio, reservado)
    return reservado


def _reserva_das_entradas_fora_do_central(pedido, inicio, reservado) -> None:
    """As entradas feitas direto no SCPI reservam o saldo, por **código**, até uma importação de
    pedidos começada depois do `visivel_desde` (a mesma regra do lançado). Com o código repetido
    no pedido, reservam em cada item."""
    from compras.models import EntradaForaDoCentral

    # A registrada por D5 (pedido já zerado no SCPI, spec 016) não reserva nada.
    entradas = list(EntradaForaDoCentral.objects.filter(pedido=pedido, sem_reserva=False))
    if not entradas:
        return
    por_codigo: dict[str, list[ItemPedidoCompra]] = defaultdict(list)
    for item in pedido.itens.all():
        por_codigo[norm_u(item.codigo)].append(item)
    for entrada in entradas:
        if not regras.reserva_de(
            "LANCADO", visivel_desde=entrada.visivel_desde, inicio_ultima_importacao=inicio
        ):
            continue
        for linha in entrada.itens:
            for item in por_codigo.get(norm_u(linha["codigo"]), []):
                reservado[item.pk].append(Decimal(str(linha["quantidade"])))


@dataclass(frozen=True)
class LinhaSaldo:
    item: ItemPedidoCompra
    material: Material | None
    motivo: str | None  # `regras.disponibilidade`: None se o item pode ser recebido
    reservado: Decimal
    saldo_livre: Decimal

    @property
    def item_id(self) -> int:
        return self.item.pk

    @property
    def campo_erro(self) -> str:
        """O nome do campo nos erros do formulário (`regras.Erro.campo`)."""
        return f"item-{self.item.pk}"

    @property
    def numero(self) -> int:
        return self.item.item

    @property
    def eh_servico(self) -> bool:
        return self.item.codigo.startswith(regras.PREFIXO_SERVICO)

    @property
    def saldo_scpi(self) -> Decimal:
        return self.item.saldo_scpi

    @property
    def precisa_conferencia(self) -> bool:
        return self.reservado > self.item.saldo_scpi


def saldos_do_pedido(pedido: PedidoCompra, *, ignorar: int | None = None) -> list[LinhaSaldo]:
    """Os itens do pedido, com o material do cadastro, a disponibilidade, o reservado e o saldo
    livre. O pedido (ou o item) ausente, de outro exercício ou travado é visto pelo
    `estado_do_pedido`; aqui cada item diz o seu motivo. `ignorar`: veja `reservado_por_item`."""
    itens = list(pedido.itens.all())
    materiais = {
        norm_u(m.codigo): m for m in Material.objects.filter(codigo__in=[i.codigo for i in itens])
    }
    reservado = reservado_por_item(pedido, ignorar=ignorar)
    exercicio = timezone.localdate().year
    linhas = []
    for item in itens:
        material = materiais.get(norm_u(item.codigo))
        visivel = None if material is None else not material.oculto
        # O `pedido` do item é o objeto que já temos (evita uma consulta por item).
        item.pedido = pedido
        motivo = regras.disponibilidade(item, material_visivel=visivel, exercicio_atual=exercicio)
        reservas = reservado.get(item.pk, [])
        linhas.append(
            LinhaSaldo(
                item=item,
                material=material,
                motivo=motivo,
                reservado=sum(reservas, Decimal(0)),
                saldo_livre=regras.saldo_livre(item.saldo_scpi, reservas),
            )
        )
    return linhas


def travas_abertas(pedido: PedidoCompra) -> list[TravaPedido]:
    return list(pedido.travas.filter(destravada_em__isnull=True).order_by("criada_em", "id"))


def estado_do_pedido(pedido: PedidoCompra, linhas: list[LinhaSaldo] | None = None) -> str:
    """Um de `ESTADOS`: fora do exercício, ausente, travado, precisa de conferência (algum item com
    o reservado maior que o saldo do SCPI) ou disponível. Calculado, nunca guardado."""
    if pedido.exercicio != timezone.localdate().year:
        return "fora_do_exercicio"
    if pedido.ausente_desde_id is not None:
        return "ausente"
    if pedido.travas.filter(destravada_em__isnull=True).exists():
        return "travado"
    linhas = saldos_do_pedido(pedido) if linhas is None else linhas
    if any(linha.precisa_conferencia for linha in linhas):
        return "precisa_conferencia"
    return "disponivel"


def recusa_do_pedido(estado: str) -> str | None:
    """O motivo de o pedido não aceitar recebimento, pelo estado; `None` se aceita."""
    return {
        "fora_do_exercicio": "o pedido é de outro exercício",
        "ausente": "o pedido não veio na última importação",
        "travado": "o pedido está travado",
    }.get(estado)


def estados_dos_pedidos(pedidos: list[PedidoCompra]) -> dict[int, str]:
    """O estado de cada pedido de uma lista, em poucas consultas (a lista de pedidos). É o mesmo
    cálculo do `estado_do_pedido`: fora do exercício, ausente, travado, precisa de conferência."""
    ids = [p.pk for p in pedidos]
    travados = set(
        TravaPedido.objects.filter(pedido_id__in=ids, destravada_em__isnull=True).values_list(
            "pedido_id", flat=True
        )
    )
    inicio_por_exercicio = {}
    for exercicio_do_pedido in {p.exercicio for p in pedidos}:
        ultima = ultima_importacao_pedidos(exercicio_do_pedido)
        inicio_por_exercicio[exercicio_do_pedido] = ultima.inicio if ultima else None
    exercicio_do_pedido_por_id = {p.pk: p.exercicio for p in pedidos}
    reservado: dict[int, Decimal] = defaultdict(Decimal)
    for linha in ItemRecebimento.objects.filter(recebimento__pedido_id__in=ids).select_related(
        "recebimento"
    ):
        recebimento = linha.recebimento
        if regras.reserva_de(
            recebimento.status,
            visivel_desde=recebimento.visivel_desde,
            inicio_ultima_importacao=inicio_por_exercicio[
                exercicio_do_pedido_por_id[recebimento.pedido_id]
            ],
        ):
            reservado[linha.item_id] += linha.quantidade
    com_conferencia = {
        item.pedido_id
        for item in ItemPedidoCompra.objects.filter(pedido_id__in=ids)
        if reservado.get(item.pk, Decimal(0)) > item.saldo_scpi
    }
    exercicio = timezone.localdate().year
    estados = {}
    for pedido in pedidos:
        if pedido.exercicio != exercicio:
            estados[pedido.pk] = "fora_do_exercicio"
        elif pedido.ausente_desde_id is not None:
            estados[pedido.pk] = "ausente"
        elif pedido.pk in travados:
            estados[pedido.pk] = "travado"
        elif pedido.pk in com_conferencia:
            estados[pedido.pk] = "precisa_conferencia"
        else:
            estados[pedido.pk] = "disponivel"
    return estados


@dataclass(frozen=True)
class Indicador:
    """Um número do balanço do pedido (contrato `pedido.md`): o rótulo, o valor (quantidade ou
    contagem), o complemento que o acompanha ("UN", "de 4 itens") e as notas de baixo."""

    rotulo: str
    valor: Decimal | int | None  # None: sem número (item fora do relatório), vira traço
    complemento: str = ""
    notas: tuple[str, ...] = ()
    forte: bool = False


@dataclass(frozen=True)
class Balanco:
    """O balanço SCPI x Central do topo do pedido. `central` é `None` sem material (só serviços)."""

    scpi: list[Indicador]
    central: list[Indicador] | None


def _plural(n: int, singular: str, plural: str) -> str:
    return singular if n == 1 else plural


def _contado(n: int, total: int, singular: str, plural: str) -> tuple[int, str]:
    return n, f"de {total} {_plural(total, singular, plural)}"


def _nota_dos_abertos(abertos: list[Recebimento]) -> tuple[str, ...]:
    """A nota do "Reservado": o recebimento aberto (rótulo e estado) ou quantos estão abertos, com
    os que pedem atenção. O lançado reserva, mas não aparece aqui: está em Entregas."""
    if not abertos:
        return ()
    if len(abertos) == 1:
        return (f"{abertos[0].rotulo} · {abertos[0].get_status_display()}",)
    nota = f"{len(abertos)} recebimentos abertos"
    partes = []
    for status, texto in (
        (Recebimento.Status.ERRO, "com erro"),
        (Recebimento.Status.VERIFICAR, "em verificação"),
        (Recebimento.Status.EM_LANCAMENTO, "em lançamento"),
    ):
        n = sum(1 for r in abertos if r.status == status)
        if n:
            partes.append(f"{n} {texto}")
    return (f"{nota}: {', '.join(partes)}" if partes else nota,)


def _nota_fora(d: dict) -> tuple[str, ...]:
    desde = d.get("fora_desde")
    return (f"ausente do relatório desde {desde:%d/%m}" if desde else "ausente do relatório",)


def _livre(d: dict) -> bool:
    """O item entra em "Livre para receber": fora do relatório ou com motivo de indisponibilidade
    não conta (o mesmo item que a tabela destaca)."""
    linha = d["linha"]
    return not d.get("fora") and linha.motivo is None and linha.saldo_livre > 0


def balanco_do_pedido(
    itens: list[dict],
    abertos: list[Recebimento],
    ultima_entrega: date | None,
    pode_receber: bool,
) -> Balanco:
    """Os indicadores do topo do pedido (contrato `pedido.md`, "Balanço"), de dados já lidos:
    `itens` são os dicts da view (`linha`, `resumo`, `por_quantidade`, `fora`, `fora_desde`). Um
    material só: as quantidades (se for por quantidade); dois ou mais: "N de M itens". M conta só os
    materiais (o serviço é o código `800.`); só serviços, o SCPI conta serviços e o Central não
    aparece. O item (ou o pedido) fora do relatório tem os números da última posição: conta em M,
    Pedido e Já entrou, mas não em Saldo a entregar nem em Livre para receber."""
    materiais = [d for d in itens if not d["linha"].eh_servico]
    servicos = [d for d in itens if d["linha"].eh_servico]
    # O serviço não entra nos números do Central, mas um recebimento preparado antes de a regra
    # existir pode reservá-lo: a nota do Reservado não deixa isso escondido.
    reservados = sum(1 for d in servicos if d["linha"].reservado > 0)
    nota_servicos_reservados = (
        (f"e {reservados} {_plural(reservados, 'serviço reservado', 'serviços reservados')}",)
        if reservados
        else ()
    )

    def tem_saldo(d: dict) -> bool:
        return not d.get("fora") and d["linha"].saldo_scpi > 0

    if not materiais and servicos:
        total = len(servicos)
        return Balanco(
            scpi=[
                Indicador("Pedido", total, _plural(total, "serviço", "serviços")),
                Indicador(
                    "Já entrou",
                    *_contado(
                        sum(1 for d in servicos if d["linha"].item.ja_entrou > 0),
                        total,
                        "serviço",
                        "serviços",
                    ),
                ),
                Indicador(
                    "Saldo a entregar",
                    *_contado(
                        sum(1 for d in servicos if tem_saldo(d)), total, "serviço", "serviços"
                    ),
                ),
            ],
            central=[
                Indicador(
                    "Reservado",
                    reservados,
                    _plural(reservados, "serviço", "serviços"),
                    _nota_dos_abertos(abertos),
                )
            ]
            if reservados
            else None,
        )

    nota_servicos = ()
    if servicos:
        nota_servicos = (f"e {len(servicos)} {_plural(len(servicos), 'serviço', 'serviços')}",)
    total = len(materiais)
    quantidade_unica = total == 1 and materiais[0]["por_quantidade"]
    por_quantidade = [d for d in materiais if d["por_quantidade"]]
    tem_livre = any(_livre(d) for d in por_quantidade)
    nota_livre = ("não aceita recebimento agora",) if tem_livre and not pode_receber else ()
    # Saldo livre só em item com motivo de indisponibilidade: o topo diz por que não se recebe.
    if not tem_livre and not pode_receber:
        barrados = [
            d
            for d in por_quantidade
            if not d.get("fora") and d["linha"].motivo and d["linha"].saldo_livre > 0
        ]
        if barrados:
            nota_livre = ("nenhum item pode ser recebido agora: o motivo está em cada item",)
        elif not por_quantidade:
            # Só materiais por valor (`T`): o Central não os recebe, e o topo diz por quê.
            nota_livre = ("controlados por valor: o Central não os recebe",)
    nota_recebido = (f"última entrega {ultima_entrega:%d/%m}",) if ultima_entrega else ()
    nota_reservado = _nota_dos_abertos(abertos) + nota_servicos_reservados

    if quantidade_unica:
        d = materiais[0]
        item, linha = d["linha"].item, d["linha"]
        fora = bool(d.get("fora"))
        scpi = [
            Indicador("Pedido", item.quantidade, item.unidade, nota_servicos),
            Indicador("Já entrou", item.ja_entrou),
            Indicador(
                "Saldo a entregar",
                None if fora else item.saldo_scpi,
                notas=_nota_fora(d) if fora else (),
            ),
        ]
        if fora:
            livre = Indicador("Livre para receber", None, notas=_nota_fora(d))
        else:
            livre = Indicador(
                "Livre para receber",
                linha.saldo_livre if linha.motivo is None else 0,
                "",
                (f"Indisponível: {linha.motivo}",) if linha.motivo else nota_livre,
                pode_receber,
            )
        central = [
            Indicador("Recebido", d["resumo"].recebido_central, "", nota_recebido),
            Indicador("Reservado", linha.reservado, "", nota_reservado),
            livre,
        ]
        return Balanco(scpi=scpi, central=central)

    def contar(grupo, teste, rotulo, notas=(), forte=False):
        n = sum(1 for d in grupo if teste(d))
        return Indicador(rotulo, *_contado(n, total, "item", "itens"), notas, forte)

    scpi = [
        Indicador("Pedido", total, _plural(total, "item", "itens"), nota_servicos),
        contar(materiais, lambda d: d["linha"].item.ja_entrou > 0, "Já entrou"),
        contar(materiais, tem_saldo, "Saldo a entregar"),
    ]
    # O item por valor não se recebe por quantidade (a tabela mostra traço): fica fora das
    # contagens do Central, mas conta em M.
    central = [
        contar(
            por_quantidade, lambda d: d["resumo"].recebido_central > 0, "Recebido", nota_recebido
        ),
        contar(por_quantidade, lambda d: d["linha"].reservado > 0, "Reservado", nota_reservado),
        contar(por_quantidade, _livre, "Livre para receber", nota_livre, pode_receber),
    ]
    return Balanco(scpi=scpi, central=central if total else None)


@dataclass(frozen=True)
class LinhaFilaEntradas:
    """Um recebimento preparado na fila do robô de entradas, com o motivo se está bloqueado."""

    rotulo: str
    pk: int
    pedido_pk: int
    pedido_rotulo: str
    fornecedor: str
    nf: str
    data: date
    itens: int
    motivo: str  # vazio: o robô pode lançar

    @property
    def apto(self) -> bool:
        return not self.motivo


@dataclass(frozen=True)
class FilaEntradas:
    linhas: list[LinhaFilaEntradas]

    @property
    def aptos(self) -> int:
        return sum(1 for linha in self.linhas if linha.apto)

    @property
    def total(self) -> int:
        return len(self.linhas)


def fila_entradas() -> FilaEntradas:
    """Os recebimentos preparados, na ordem em que o robô os percorre (a da preparação): os
    aptos com caixa de marcar e os bloqueados com o motivo. Usa a mesma regra do robô
    (`compras.robo.motivo_de_bloqueio`), que o robô confere de novo ao abrir cada pedido."""
    from compras.robo import motivo_de_bloqueio

    hoje = timezone.localdate()
    recebimentos = (
        Recebimento.objects.filter(status=Recebimento.Status.PREPARADO)
        .select_related("pedido")
        .annotate(n_itens=Count("itens"))
        .order_by("pk")
    )
    return FilaEntradas(
        [
            LinhaFilaEntradas(
                rotulo=r.rotulo,
                pk=r.pk,
                pedido_pk=r.pedido_id,
                pedido_rotulo=r.pedido.rotulo,
                fornecedor=r.pedido.fornecedor_nome or r.fornecedor_codigo,
                nf=r.nf,
                data=r.data_recebimento,
                itens=r.n_itens,
                motivo=motivo_de_bloqueio(r, hoje),
            )
            for r in recebimentos
        ]
    )


def contar_recebimentos_travados(com_em_lancamento: bool) -> int:
    """Recebimentos em `VERIFICAR` ou `ERRO` e, com `com_em_lancamento`, os `EM_LANCAMENTO` (o
    contador do item Automações, spec 015: durante uma execução de entradas, o em lançamento é o
    robô trabalhando)."""
    estados = [Recebimento.Status.VERIFICAR, Recebimento.Status.ERRO]
    if com_em_lancamento:
        estados.append(Recebimento.Status.EM_LANCAMENTO)
    return Recebimento.objects.filter(status__in=estados).count()


def ha_recebimento_em_lancamento() -> bool:
    return Recebimento.objects.filter(status=Recebimento.Status.EM_LANCAMENTO).exists()


def liberacao(recebimento: Recebimento) -> list[str]:
    """As faltas das três provas para liberar (ou cancelar) um recebimento em verificação (R16);
    vazia quando pode. Só lê: `regras.tres_provas` decide, com o que o banco tem:

    - a extração posterior é uma conferência de verificação da tentativa mais recente, feita por
      uma extração bem-sucedida que não é de arquivo (`conciliar_verificar` só grava essas);
    - as candidatas são as de todas as conferências da tentativa;
    - o "Já Entrou" da tela antes do Salvar está na foto da tentativa; a importação posterior é a
      última importação de pedidos bem-sucedida do exercício, começada depois dela e lida do SCPI
      na hora: um CSV já baixado (`de_arquivo`) pode ser de antes da tentativa e traria de volta
      o "Já Entrou" antigo, então, enquanto ele for a última, a prova não existe."""
    from compras.conciliacao import ultima_tentativa
    from compras.models import CandidataEntrada, ConferenciaRecebimento

    tentativa = ultima_tentativa(recebimento)
    if tentativa is None:
        return ["Não há tentativa registrada deste recebimento: confira a entrada no SCPI."]
    conferencias = ConferenciaRecebimento.objects.filter(
        recebimento=recebimento, tipo=ConferenciaRecebimento.Tipo.VERIFICAR, tentativa=tentativa
    )
    numeros = CandidataEntrada.objects.filter(conferencia__in=conferencias).values_list(
        "requisicao__requisicao", flat=True
    )
    importacao = ultima_importacao_pedidos(recebimento.pedido.exercicio)
    posterior = (
        importacao is not None
        and importacao.inicio > tentativa.momento
        and not importacao.de_arquivo
    )
    antes_da_tela = {i["item"]: i["ja_entrou"] for i in (tentativa.foto or {}).get("tela", [])}
    atuais = {
        i.item: i
        for i in ItemPedidoCompra.objects.filter(
            pedido=recebimento.pedido, item__in=antes_da_tela or [0]
        )
    }
    itens = []
    for linha in (tentativa.foto or {}).get("itens", []):
        numero = linha["item"]
        if numero not in antes_da_tela:
            # Sem a tela registrada antes do Salvar não há o que comparar: lado seguro.
            return [
                f"A tela do SCPI não foi registrada antes do Salvar (item {numero}): "
                "não dá para provar o 'Já Entrou'."
            ]
        atual = atuais.get(numero)
        itens.append(
            regras.ItemDaProva(
                item=numero,
                antes=Decimal(antes_da_tela[numero]),
                presente=atual is not None and atual.ausente_desde_id is None,
                depois=atual.ja_entrou if atual is not None else None,
            )
        )
    return regras.tres_provas(
        momento=timezone.localtime(tentativa.momento),
        extracao_posterior=conferencias.exists(),
        candidatas=list(numeros),
        importacao_posterior=posterior,
        itens=itens,
    )


@dataclass(frozen=True)
class RecebimentoParaResolver:
    """Um recebimento que o robô deixou em verificação ou com erro, com o que a aba mostra: as
    candidatas (com "É esta") e, só nos em verificação, as faltas das três provas."""

    recebimento: Recebimento
    em_verificacao: bool
    candidatas: list  # `CandidataEntrada` de todas as conferências da tentativa, uma por número
    faltas: list[str]

    @property
    def pode_liberar(self) -> bool:
        return self.em_verificacao and not self.faltas


def verificacoes_entradas() -> list[RecebimentoParaResolver]:
    """Os recebimentos em verificação (ou em lançamento sem robô) e com erro, na ordem do número,
    para a região "Em verificação e com erro" da aba Entradas no SCPI.

    As candidatas são as de todas as conferências da tentativa atual, uma vez cada requisição,
    pela foto mais recente: a que apareceu numa conferência e sumiu da seguinte continua
    bloqueando a liberação (`liberacao`), e tem de estar na tela para o "É esta"."""
    from compras.conciliacao import ultima_tentativa
    from compras.models import CandidataEntrada, ConferenciaRecebimento

    abertos = (
        Recebimento.objects.filter(
            status__in=(
                Recebimento.Status.VERIFICAR,
                Recebimento.Status.EM_LANCAMENTO,
                Recebimento.Status.ERRO,
            )
        )
        .select_related("pedido")
        .order_by("pk")
    )
    resultado = []
    for recebimento in abertos:
        em_verificacao = recebimento.status != Recebimento.Status.ERRO
        candidatas = []
        faltas = []
        if em_verificacao:
            faltas = liberacao(recebimento)
            conferencias = ConferenciaRecebimento.objects.filter(
                recebimento=recebimento, tipo=ConferenciaRecebimento.Tipo.VERIFICAR
            )
            tentativa = ultima_tentativa(recebimento)
            if tentativa is not None:
                conferencias = conferencias.filter(tentativa=tentativa)
            vistas = set()
            for candidata in (
                CandidataEntrada.objects.filter(conferencia__in=conferencias)
                .select_related("requisicao")
                .order_by("-conferencia__criada_em", "-conferencia__pk", "ordem")
            ):
                if candidata.requisicao.requisicao not in vistas:
                    vistas.add(candidata.requisicao.requisicao)
                    candidatas.append(candidata)
        resultado.append(RecebimentoParaResolver(recebimento, em_verificacao, candidatas, faltas))
    return resultado


# O marco de quando a primeira extração não trouxe nenhuma entrada: abaixo de qualquer número.
MARCO_VAZIO = "000000/00"


def marco() -> str | None:
    """O `maior_requisicao` da primeira extração de entradas bem-sucedida: o que tem número até ele
    é história anterior ao Central (R18). None sem nenhuma extração ainda.

    A primeira extração fixa o marco mesmo vazia (`MARCO_VAZIO`): se ele ficasse para a primeira
    extração com entradas, a entrada feita à mão depois da vazia viraria história, sem registro
    nem trava."""
    from compras.models import ExtracaoEntradas

    primeira = (
        ExtracaoEntradas.objects.filter(importacao__situacao=Importacao.Situacao.SUCESSO)
        .order_by("importacao__inicio", "pk")
        .first()
    )
    if primeira is None:
        return None
    return primeira.maior_requisicao or MARCO_VAZIO


def _conclusivas(recebimento):
    from compras.models import ConferenciaRecebimento

    return ConferenciaRecebimento.objects.filter(
        recebimento=recebimento,
        tipo__in=(
            ConferenciaRecebimento.Tipo.LANCAMENTO,
            ConferenciaRecebimento.Tipo.REVISAO,
        ),
    ).exclude(veredito=ConferenciaRecebimento.Veredito.AGUARDANDO)


def veredito_atual(recebimento):
    """A última conferência conclusiva do recebimento lançado (o veredito atual); None é
    "Aguardando"."""
    return _conclusivas(recebimento).order_by("-criada_em", "-pk").first()


FILTROS_VEREDITO = (
    ("divergencias", "Divergências"),
    ("aguardando", "Aguardando"),
    ("comprovados", "Comprovados"),
    ("todos", "Todos"),
)
POR_PAGINA_VEREDITOS = 50
PROBLEMAS = ("DIVERGENTE", "NAO_ENCONTRADO", "DUPLICADO", "CONFLITO")


def vereditos(filtro: str = "divergencias", pagina: int | str = 1):
    """Os recebimentos lançados com o veredito atual, filtrados e paginados (50 por página).

    O veredito atual (o da última conferência conclusiva, como `veredito_atual`) vem numa
    subconsulta, o filtro é SQL e só as conferências da página pedida são lidas."""
    from django.core.paginator import Paginator

    atual = _conclusivas(OuterRef("pk")).order_by("-criada_em", "-pk")
    lancados = (
        Recebimento.objects.filter(status=Recebimento.Status.LANCADO)
        .select_related("pedido")
        .annotate(
            atual_pk=Subquery(atual.values("pk")[:1]),
            atual_veredito=Coalesce(
                Subquery(atual.values("veredito")[:1]),
                Value("AGUARDANDO"),
                output_field=CharField(),
            ),
        )
        .order_by("-lancado_em", "-pk")
    )
    if filtro == "divergencias":
        lancados = lancados.filter(atual_veredito__in=PROBLEMAS)
    elif filtro == "aguardando":
        lancados = lancados.filter(atual_veredito="AGUARDANDO")
    elif filtro == "comprovados":
        lancados = lancados.filter(atual_veredito="COMPROVADO")
    pagina_obtida = Paginator(lancados, POR_PAGINA_VEREDITOS).get_page(pagina)
    recebimentos = list(pagina_obtida.object_list)
    conferencias = ConferenciaRecebimento.objects.in_bulk(
        [r.atual_pk for r in recebimentos if r.atual_pk]
    )
    pagina_obtida.object_list = [
        {
            "recebimento": r,
            "conferencia": conferencias.get(r.atual_pk),
            "veredito": r.atual_veredito,
        }
        for r in recebimentos
    ]
    return pagina_obtida


def ultima_extracao_entradas():
    from compras.models import ExtracaoEntradas

    return (
        ExtracaoEntradas.objects.select_related("importacao")
        .order_by("-importacao__inicio", "-pk")
        .first()
    )


# --- Spec 016: situação, entregas e estoque (PR 1) ----------------------------------------------

ABERTOS = ("PREPARADO", "ERRO", "EM_LANCAMENTO", "VERIFICAR")
BLOCO_IDS = 1000  # o `IN` de cada consulta, para listas de alguns milhares de pedidos


def _em_blocos(ids: list[int]):
    for inicio in range(0, len(ids), BLOCO_IDS):
        yield ids[inicio : inicio + BLOCO_IDS]


def modo_do_exercicio(exercicio: int) -> str:
    """O modo de operação do exercício (research R12). Até o PR 4 toda importação de pedidos é a
    filtrada ("Apenas com saldo a entregar"), então o modo é sempre o filtrado."""
    from compras.situacao import FILTRADO

    return FILTRADO


def fotos_dos_pedidos(pedidos: list[PedidoCompra]) -> dict:
    """A foto de cada pedido para `compras.situacao` (research R1), em poucas consultas por bloco
    de ids: itens, a soma lançada pelo Central por item, recebimentos abertos e travas. Os pedidos
    vêm com o `atualizado_por` (a importação da última posição) já lido ou lido aqui."""
    from django.db.models import Sum

    from compras import situacao

    if not pedidos:
        return {}
    ids = [p.pk for p in pedidos]
    itens: dict[int, list[ItemPedidoCompra]] = defaultdict(list)
    recebido: dict[int, Decimal] = {}
    abertos: set[int] = set()
    travados: set[int] = set()
    for bloco in _em_blocos(ids):
        for item in ItemPedidoCompra.objects.filter(pedido_id__in=bloco).order_by("item"):
            itens[item.pedido_id].append(item)
        recebido.update(
            ItemRecebimento.objects.filter(
                item__pedido_id__in=bloco, recebimento__status=Recebimento.Status.LANCADO
            )
            .values("item_id")
            .annotate(total=Sum("quantidade"))
            .values_list("item_id", "total")
        )
        abertos.update(
            Recebimento.objects.filter(pedido_id__in=bloco, status__in=ABERTOS).values_list(
                "pedido_id", flat=True
            )
        )
        travados.update(
            TravaPedido.objects.filter(pedido_id__in=bloco, destravada_em__isnull=True).values_list(
                "pedido_id", flat=True
            )
        )
    inicios = dict(
        Importacao.objects.filter(pk__in={p.atualizado_por_id for p in pedidos}).values_list(
            "pk", "inicio"
        )
    )
    atual = timezone.localdate().year
    modos = {e: modo_do_exercicio(e) for e in {p.exercicio for p in pedidos}}
    fotos = {}
    for pedido in pedidos:
        fotos[pedido.pk] = situacao.FotoPedido(
            exercicio=pedido.exercicio,
            exercicio_atual=atual,
            presente=pedido.ausente_desde_id is None,
            itens=tuple(
                situacao.FotoItem(
                    id=i.pk,
                    numero=i.item,
                    codigo=i.codigo,
                    unidade=i.unidade,
                    controle=i.controle,
                    quantidade=i.quantidade,
                    anulado=i.anulado,
                    subpedido=i.pedida,
                    ja_entrou=i.ja_entrou,
                    saldo_scpi=i.saldo_scpi,
                    presente=i.ausente_desde_id is None,
                    recebido_central=recebido.get(i.pk) or Decimal(0),
                )
                for i in itens.get(pedido.pk, [])
            ),
            tem_recebimento_aberto=pedido.pk in abertos,
            tem_trava=pedido.pk in travados,
            modo=modos[pedido.exercicio],
            posicao_em=inicios.get(pedido.atualizado_por_id),
        )
    return fotos


def situacoes_dos_pedidos(pedidos: list[PedidoCompra]) -> dict:
    """{pk → `compras.situacao.Situacao`}, pela mesma regra na lista e na página."""
    from compras.situacao import situacao

    return {pk: situacao(foto) for pk, foto in fotos_dos_pedidos(pedidos).items()}


def ultima_entrega(ids: list[int]) -> dict[int, date]:
    """A maior data de entrega de cada pedido (FR-006): os recebimentos lançados
    (`data_recebimento`) e as requisições externas ligadas (`DATAE`), inclusive as ambíguas por
    item. Uma consulta por fonte e bloco."""
    from django.db.models import Max

    from compras.models import EntradaForaDoCentral

    ultimas: dict[int, date] = {}

    def juntar(pares):
        for pedido_id, data in pares:
            if data is not None and (pedido_id not in ultimas or data > ultimas[pedido_id]):
                ultimas[pedido_id] = data

    for bloco in _em_blocos(list(ids)):
        juntar(
            Recebimento.objects.filter(pedido_id__in=bloco, status=Recebimento.Status.LANCADO)
            .values("pedido_id")
            .annotate(ultima=Max("data_recebimento"))
            .values_list("pedido_id", "ultima")
        )
        juntar(
            EntradaForaDoCentral.objects.filter(pedido_id__in=bloco)
            .values("pedido_id")
            .annotate(ultima=Max("requisicao__data_entrada"))
            .values_list("pedido_id", "ultima")
        )
    return ultimas


def preselecao_situacao(consulta):
    """Os candidatos de "Concluídos", "Anulados ou excluídos" e "Outras situações finais" (research
    R2): ausentes, ou presentes sem item `Q` presente com saldo. A situação de cada um é decidida
    pela regra pura; um teste confere que este filtro nunca deixa de fora quem ela classificaria
    num desses filtros."""
    from django.db.models import Exists

    com_saldo_q = ItemPedidoCompra.objects.filter(
        pedido=OuterRef("pk"),
        controle=regras.CONTROLE_QUANTIDADE,
        ausente_desde__isnull=True,
        saldo_scpi__gt=0,
    )
    return consulta.filter(Q(ausente_desde__isnull=False) | ~Exists(com_saldo_q))


@dataclass(frozen=True)
class Estoque:
    """O estoque de hoje de um código comprado, pelo de/para (P4, research R7)."""

    consultado: str  # o canônico (ou o próprio código, sem par)
    quantidade: Decimal | None  # None: "Estoque indisponível"
    em: object | None  # `Material.estoque_em`
    unidade: str

    @property
    def disponivel(self) -> bool:
        return self.quantidade is not None


def estoque_dos_itens(codigos: list[str]) -> dict[str, Estoque]:
    """{código comprado normalizado → `Estoque`}. Resolve o de/para antes de ler o estoque: o
    canônico cadastrado, visível e com posição (`estoque_em`) mostra o saldo e a data, mesmo com o
    original oculto; canônico oculto, fora do cadastro ou sem posição é "Estoque indisponível". Sem
    par, a mesma regra no próprio código. Zero com posição é 0."""
    from catalogo.consultas_curva import canonicos
    from catalogo.depara import CicloDePara, canonico_de

    try:
        mapa = canonicos()
    except CicloDePara:
        mapa = {}
    consultados = {norm_u(c): canonico_de(c, mapa)[0] for c in codigos}
    materiais = {
        norm_u(m.codigo): m for m in Material.objects.filter(codigo__in=set(consultados.values()))
    }
    resultado = {}
    for chave, consultado in consultados.items():
        material = materiais.get(norm_u(consultado))
        if material is None or material.oculto or material.estoque_em is None:
            resultado[chave] = Estoque(consultado, None, None, "")
        else:
            resultado[chave] = Estoque(
                consultado, material.estoque, material.estoque_em, material.unidade
            )
    return resultado


def entregas_do_pedido(pedido: PedidoCompra, itens: list[ItemPedidoCompra] | None = None):
    """As entregas do pedido montadas por `compras.entregas.montar` (research R8): os
    recebimentos lançados com os itens e as requisições externas ligadas com os itens e a unidade
    lida do SCPI."""
    from compras import entregas
    from compras.models import EntradaForaDoCentral

    itens = list(pedido.itens.all()) if itens is None else itens
    linhas_por_recebimento: dict[int, list] = defaultdict(list)
    lancados = list(
        Recebimento.objects.filter(pedido=pedido, status=Recebimento.Status.LANCADO).order_by("pk")
    )
    for linha in ItemRecebimento.objects.filter(recebimento__in=lancados):
        linhas_por_recebimento[linha.recebimento_id].append((linha.item_id, linha.quantidade))
    recebimentos = [
        entregas.RecebimentoEntrega(
            r.pk, r.rotulo, r.data_recebimento, r.nf, tuple(linhas_por_recebimento[r.pk])
        )
        for r in lancados
    ]
    externas = []
    for entrada in (
        EntradaForaDoCentral.objects.filter(pedido=pedido)
        .select_related("requisicao")
        .prefetch_related("requisicao__itens")
    ):
        requisicao = entrada.requisicao
        linhas = tuple((i.codigo, i.unidade, i.quantidade) for i in requisicao.itens.all())
        if not linhas:  # a requisição sem os itens lidos: os da entrada, sem unidade
            linhas = tuple(
                (i["codigo"], "", Decimal(str(i["quantidade"]))) for i in entrada.itens or []
            )
        externas.append(
            entregas.ExternaEntrega(
                requisicao=requisicao.requisicao,
                ordem=(entrada.ano, entrada.numero),
                data=requisicao.data_entrada,
                nf=requisicao.nf,
                linhas=linhas,
            )
        )
    return entregas.montar(
        [
            entregas.ItemEntrega(i.pk, i.item, i.codigo, i.unidade, i.controle, i.ja_entrou)
            for i in itens
        ],
        recebimentos,
        externas,
    )


# --- Spec 016: linha do tempo do pedido (PR 2) ---------------------------------------------------

# Sem nenhum registro da linha do tempo no banco, a cobertura começa na data da migration
# `compras/0011` (contrato `linha-do-tempo.md`, FR-019).
INICIO_HISTORICO_PADRAO = date(2026, 12, 11)


def inicio_do_historico() -> date:
    """A data do primeiro registro de linha do tempo gravado (a primeira importação ou o primeiro
    serviço de recebimento depois da implantação). Pela chave primária: nada percorre a tabela
    (na das alterações, o índice da chave com o filtro do `legado`, que só a migration gravou)."""
    from compras.models import AlteracaoRecebimento, ClassificacaoPedido, MudancaItemPedido

    primeiros = [
        m.objects.order_by("pk").values_list("momento", flat=True).first()
        for m in (MudancaItemPedido, ClassificacaoPedido)
    ]
    # A edição de um recebimento pode ser o primeiro registro; o legado (da migration) não conta.
    primeiros.append(
        AlteracaoRecebimento.objects.filter(legado=False)
        .order_by("pk")
        .values_list("momento", flat=True)
        .first()
    )
    momentos = [m for m in primeiros if m is not None]
    return timezone.localdate(min(momentos)) if momentos else INICIO_HISTORICO_PADRAO


def _tupla_menor(campos: tuple[str, ...], valores: tuple[int, ...]) -> Q:
    """`(campos) < (valores)` na ordem lexicográfica."""
    resultado = Q(pk__in=[])
    iguais: dict = {}
    for campo, valor in zip(campos, valores, strict=True):
        resultado |= Q(**iguais, **{f"{campo}__lt": valor})
        iguais[campo] = valor
    return resultado


def _abaixo(antes, tipo: str, campo: str, ids: tuple[str, ...], *, so_data: bool = False) -> Q:
    """O filtro dos eventos de uma fonte abaixo do cursor, na mesma chave de `historico.chave`:
    `campo` é o instante (ou a data, na fonte só com data) e `ids` os campos do identificador."""
    from datetime import datetime, time, timedelta

    from compras.historico import ORDEM_DO_TIPO

    if antes is None:
        return Q()
    data, cursor_so_data, hora, ordem, ident = antes
    minha = ORDEM_DO_TIPO[tipo]
    if so_data:
        if not cursor_so_data:
            return Q(**{f"{campo}__lt": data})  # o só com data é do fim do dia
        limite = data
    elif cursor_so_data:
        fim = timezone.make_aware(datetime.combine(data + timedelta(days=1), time.min))
        return Q(**{f"{campo}__lt": fim})
    else:
        limite = timezone.make_aware(datetime.combine(data, hora))
    if minha < ordem:
        return Q(**{f"{campo}__lte": limite})
    if minha > ordem:
        return Q(**{f"{campo}__lt": limite})
    return Q(**{f"{campo}__lt": limite}) | (Q(**{campo: limite}) & _tupla_menor(ids, ident))


def _nome(usuario) -> str:
    if usuario is None:
        return ""
    return usuario.get_full_name() or usuario.username


def _quando(momento):
    local = timezone.localtime(momento)
    return local.date(), local.time()


def _numero(valor) -> str:
    """O valor gravado com todas as casas (o 07.13 traz até 6), sem zeros à direita, em pt-BR."""
    t = f"{Decimal(str(valor)):f}"
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.replace(".", ",")


def eventos_do_pedido(pedido: PedidoCompra, antes: tuple | None = None):
    """O bloco da linha do tempo abaixo do cursor `antes` (o topo, sem ele) e o cursor do próximo,
    se houver. Cada fonte traz no máximo `TAMANHO_BLOCO + 1` eventos abaixo do cursor, pelos
    índices `(pedido, momento, id)`; nos agrupados, o limite vale para os grupos."""
    from django.urls import reverse

    from compras import historico
    from compras import situacao as regra
    from compras.historico import Evento
    from compras.models import (
        AlteracaoRecebimento,
        ClassificacaoPedido,
        EntradaForaDoCentral,
        MudancaItemPedido,
        TentativaEntrada,
        TransicaoPedido,
    )

    limite = historico.TAMANHO_BLOCO + 1
    eventos: list[Evento] = []

    def link(recebimento_id: int) -> str:
        return reverse("compras:recebimento", args=[recebimento_id])

    def rc(recebimento_id: int) -> str:
        return f"RC-{recebimento_id:04d}"

    # Visto pela primeira vez, ou o início da cobertura no pedido legado.
    if pedido.criado_por_id:
        criado = Importacao.objects.get(pk=pedido.criado_por_id).inicio
        dia, hora = _quando(criado)
        eventos.append(
            Evento(
                dia,
                hora,
                "visto",
                (pedido.pk,),
                f"Visto pela primeira vez na importação de {dia:%d/%m/%Y}",
            )
        )
    else:
        from datetime import time

        dia = inicio_do_historico()
        eventos.append(
            Evento(dia, time.min, "legado", (pedido.pk,), f"Visto desde antes de {dia:%d/%m/%Y}")
        )

    # Posição inicial e mudanças: um evento por (importação, item).
    for tipo, inicial in (("posicao_inicial", True), ("mudanca", False)):
        base = MudancaItemPedido.objects.filter(pedido=pedido, antes__isnull=inicial)
        grupos = list(
            base.filter(_abaixo(antes, tipo, "momento", ("importacao_id", "item_id")))
            .values_list("momento", "importacao_id", "item_id")
            .distinct()
            .order_by("-momento", "-importacao_id", "-item_id")[:limite]
        )
        if not grupos:
            continue
        chaves = {(imp, item) for _, imp, item in grupos}
        linhas: dict[tuple[int, int], list] = defaultdict(list)
        for m in base.filter(
            importacao_id__in={c[0] for c in chaves}, item_id__in={c[1] for c in chaves}
        ).select_related("item"):
            if (m.importacao_id, m.item_id) in chaves:
                linhas[(m.importacao_id, m.item_id)].append(m)
        ordem_campos = [c for c, _ in MudancaItemPedido.Campo.choices]
        for (imp, item_id), registros in linhas.items():
            registros.sort(key=lambda m: ordem_campos.index(m.campo))
            dia, hora = _quando(registros[0].momento)
            numero = registros[0].item.item
            if inicial:
                partes = ", ".join(
                    f"{m.get_campo_display()} {_numero(m.depois)}" for m in registros
                )
                texto = f"Posição inicial do item {numero}: {partes}"
            else:
                partes = "; ".join(
                    f"{m.get_campo_display()} {_numero(m.antes)} → {_numero(m.depois)}"
                    for m in registros
                )
                texto = f"Item {numero}: {partes}"
            eventos.append(Evento(dia, hora, tipo, (imp, item_id), texto))

    # Saídas e voltas do pedido e do item.
    textos_transicao = {
        TransicaoPedido.Tipo.SAIU: ("saiu", lambda t: "Saiu da importação"),
        TransicaoPedido.Tipo.VOLTOU: ("voltou", lambda t: "Voltou à importação"),
        TransicaoPedido.Tipo.ITEM_AUSENTE: (
            "item_ausente",
            lambda t: f"Item {t.item.item} ausente do relatório",
        ),
        TransicaoPedido.Tipo.ITEM_VOLTOU: (
            "item_voltou",
            lambda t: f"Item {t.item.item} voltou ao relatório",
        ),
        TransicaoPedido.Tipo.EXCLUIDO: ("excluido", lambda t: "Excluído do SCPI"),
    }
    for codigo, (tipo, texto) in textos_transicao.items():
        for t in (
            TransicaoPedido.objects.filter(pedido=pedido, tipo=codigo)
            .filter(_abaixo(antes, tipo, "momento", ("id",)))
            .select_related("item")
            .order_by("-momento", "-id")[:limite]
        ):
            eventos.append(Evento(*_quando(t.momento), tipo, (t.pk,), texto(t)))

    # Classificação.
    def rotulo(codigo: str) -> str:
        return regra.ROTULOS.get(codigo, codigo)

    for c in (
        ClassificacaoPedido.objects.filter(pedido=pedido)
        .filter(_abaixo(antes, "classificacao", "momento", ("id",)))
        .order_by("-momento", "-id")[:limite]
    ):
        if c.tipo == ClassificacaoPedido.Tipo.INICIAL:
            texto = f"Situação registrada: {rotulo(c.situacao)}"
        elif c.tipo == ClassificacaoPedido.Tipo.CONFIRMADA:
            texto = "Conclusão confirmada pelo SCPI"
        elif c.tipo == ClassificacaoPedido.Tipo.REVISTA:
            texto = f"Classificação revista: {rotulo(c.anterior)} → {rotulo(c.situacao)}"
        else:
            texto = f"Situação: {rotulo(c.anterior)} → {rotulo(c.situacao)}"
        detalhe = []
        if c.origem == regra.ORIGEM_DEDUZIDA:
            detalhe.append("deduzida pelos recebimentos")
        if c.recebimento_id:
            detalhe.append(f"depois do {rc(c.recebimento_id)}")
        eventos.append(
            Evento(*_quando(c.momento), "classificacao", (c.pk,), texto, "; ".join(detalhe))
        )

    # Recebimentos: preparado, alterado, cancelado, lançado à mão.
    # A NF da preparação: a de antes da primeira edição que a trocou (uma linha por recebimento,
    # escolhida no banco), senão a de hoje. Com uma edição de antes do histórico (legado), a NF
    # da preparação não é conhecida e não aparece.
    alteracoes = AlteracaoRecebimento.objects.filter(recebimento_id=OuterRef("pk"))
    preparados = (
        Recebimento.objects.filter(pedido=pedido)
        .filter(_abaixo(antes, "preparado", "preparado_em", ("id",)))
        .select_related("preparado_por")
        .annotate(
            nf_trocada=Subquery(
                alteracoes.filter(legado=False)
                .exclude(nf_anterior="")
                .order_by("momento", "id")
                .values("nf_anterior")[:1]
            ),
            editado_antes=Exists(
                alteracoes.filter(legado=True, tipo=AlteracaoRecebimento.Tipo.ALTERADO)
            ),
        )
        .order_by("-preparado_em", "-id")[:limite]
    )
    for r in preparados:
        texto = f"{r.rotulo} preparado por {_nome(r.preparado_por)}"
        detalhe = ""
        if r.editado_antes:
            detalhe = "NF da preparação não registrada (editado antes do histórico)"
        else:
            texto = f"{texto} (NF {r.nf_trocada or r.nf})"
        eventos.append(
            Evento(*_quando(r.preparado_em), "preparado", (r.pk,), texto, detalhe, link(r.pk))
        )
    for tipo, codigo in (
        ("alterado", AlteracaoRecebimento.Tipo.ALTERADO),
        ("cancelado", AlteracaoRecebimento.Tipo.CANCELADO),
        ("informado", AlteracaoRecebimento.Tipo.INFORMADO),
    ):
        for a in (
            AlteracaoRecebimento.objects.filter(pedido=pedido, tipo=codigo)
            .filter(_abaixo(antes, tipo, "momento", ("id",)))
            .select_related("autor")
            .order_by("-momento", "-id")[:limite]
        ):
            dia, hora = _quando(a.momento)
            if tipo == "alterado" and a.legado:
                texto = (
                    f"{rc(a.recebimento_id)}: última alteração em {dia:%d/%m/%Y}, "
                    "anterior ao histórico"
                )
            elif tipo == "alterado":
                texto = f"{rc(a.recebimento_id)} alterado por {_nome(a.autor)} (versão {a.versao})"
                if a.nf_anterior:
                    texto = f"{texto}: NF {a.nf_anterior} trocada"
            elif tipo == "informado":
                texto = (
                    f"{rc(a.recebimento_id)} ligado à requisição {a.motivo} por {_nome(a.autor)} "
                    "(a hora da entrada no SCPI não é conhecida)"
                )
            else:
                quem = f" por {_nome(a.autor)}" if a.autor_id else ""
                texto = f"{rc(a.recebimento_id)} cancelado{quem}: {a.motivo}"
            detalhe = "registro anterior ao histórico" if a.legado and tipo == "cancelado" else ""
            eventos.append(Evento(dia, hora, tipo, (a.pk,), texto, detalhe, link(a.recebimento_id)))
    for r in (
        Recebimento.objects.filter(
            pedido=pedido, via=Recebimento.Via.MANUAL, lancado_em__isnull=False
        )
        .filter(_abaixo(antes, "lancado_manual", "lancado_em", ("id",)))
        .order_by("-lancado_em", "-id")[:limite]
    ):
        eventos.append(
            Evento(
                *_quando(r.lancado_em),
                "lancado_manual",
                (r.pk,),
                f"{r.rotulo} ligado à requisição {r.requisicao_scpi} à mão",
                link=link(r.pk),
            )
        )

    # Tentativas do robô.
    Resultado = TentativaEntrada.Resultado
    for t in (
        TentativaEntrada.objects.filter(recebimento__pedido=pedido)
        .filter(_abaixo(antes, "tentativa", "momento", ("id",)))
        .select_related("recebimento")
        .order_by("-momento", "-id")[:limite]
    ):
        nome, detalhe = t.recebimento.rotulo, ""
        manual = t.recebimento.via == Recebimento.Via.MANUAL
        informada = "informada" in (t.foto or {})
        if t.resultado == Resultado.LANCADA and not manual and not informada:
            texto = f"{nome} lançado pelo robô, requisição {t.requisicao}"
        elif t.resultado in (Resultado.LANCADA, Resultado.VERIFICAR):
            texto = f"{nome} em verificação"
        elif t.resultado == Resultado.ERRO:
            texto = f"{nome} com erro"
        elif "liberada" in (t.foto or {}):
            texto, detalhe = f"{nome} liberado para relançar", str(t.foto["liberada"])
        else:
            texto = f"{nome}: tentativa ignorada, o recebimento mudou antes do lançamento"
        eventos.append(
            Evento(
                *_quando(t.momento), "tentativa", (t.pk,), texto, detalhe, link(t.recebimento_id)
            )
        )

    # Conferências: o primeiro veredito conclusivo de cada recebimento e cada mudança. A escolha é
    # do banco (o veredito anterior pela função de janela `LAG`, por recebimento); só depois vêm o
    # cursor e o limite, que antes da janela mudariam qual é o anterior.
    Veredito = ConferenciaRecebimento.Veredito
    conclusivas = (
        ConferenciaRecebimento.objects.filter(
            recebimento__pedido=pedido,
            tipo__in=[ConferenciaRecebimento.Tipo.LANCAMENTO, ConferenciaRecebimento.Tipo.REVISAO],
        )
        .exclude(veredito=Veredito.AGUARDANDO)
        .annotate(
            # Sem o `default` do LAG, que o MariaDB não aceita: o primeiro vem nulo.
            veredito_anterior=Coalesce(
                Window(
                    Lag("veredito"),
                    partition_by=[F("recebimento_id")],
                    order_by=[F("criada_em").asc(), F("id").asc()],
                ),
                Value(""),
            )
        )
        .exclude(veredito_anterior=F("veredito"))
        .values("pk")
    )
    for pk, recebimento_id, veredito, criada in (
        ConferenciaRecebimento.objects.filter(pk__in=Subquery(conclusivas))
        .filter(_abaixo(antes, "conferencia", "criada_em", ("id",)))
        .order_by("-criada_em", "-id")
        .values_list("pk", "recebimento_id", "veredito", "criada_em")[:limite]
    ):
        dia, hora = _quando(criada)
        eventos.append(
            Evento(
                dia,
                hora,
                "conferencia",
                (pk,),
                f"Conferência do {rc(recebimento_id)}: {Veredito(veredito).label}",
                link=link(recebimento_id),
            )
        )

    # Entradas de fora do Central: só a data (DATAE).
    for e in (
        EntradaForaDoCentral.objects.filter(pedido=pedido)
        .filter(_abaixo(antes, "fora", "requisicao__data_entrada", ("id",), so_data=True))
        .select_related("requisicao")
        .order_by("-requisicao__data_entrada", "-id")[:limite]
    ):
        req = e.requisicao
        eventos.append(
            Evento(
                req.data_entrada,
                None,
                "fora",
                (e.pk,),
                f"Entrada fora do Central: requisição {req.requisicao}, NF {req.nf or '—'}",
                "pedido já zerado no SCPI: sem reserva e sem trava" if e.sem_reserva else "",
            )
        )

    # Travas.
    for t in (
        TravaPedido.objects.filter(pedido=pedido)
        .filter(_abaixo(antes, "trava", "criada_em", ("id",)))
        .order_by("-criada_em", "-id")[:limite]
    ):
        eventos.append(
            Evento(
                *_quando(t.criada_em),
                "trava",
                (t.pk,),
                f"Travado: {t.get_motivo_display()}",
                t.detalhe,
            )
        )
    for t in (
        TravaPedido.objects.filter(pedido=pedido, destravada_em__isnull=False)
        .filter(_abaixo(antes, "destrava", "destravada_em", ("id",)))
        .select_related("destravada_por")
        .order_by("-destravada_em", "-id")[:limite]
    ):
        eventos.append(
            Evento(
                *_quando(t.destravada_em),
                "destrava",
                (t.pk,),
                f"Destravado por {_nome(t.destravada_por)}: {t.motivo_destrave}",
            )
        )

    return historico.cortar(eventos, antes)
