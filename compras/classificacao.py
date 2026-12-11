"""A classificação gravada dos pedidos de compra (spec 016, research R10).

A situação continua calculada (`compras.situacao`); aqui só se guarda quando ela muda, para a linha
do tempo. Dois pontos gravam, sempre na transação da operação que causou a mudança (FR-015):

- a importação de pedidos aceita, que chama `registrar(exercicio, importacao)`;
- os serviços de recebimento que mudam um pedido ausente da importação (`resolver_recebimento`,
  `cancelar_recebimento` e `ligar_a_mao`), que chamam `garantir_inicial(pedido)` antes de mudar o
  recebimento e `registrar_pedido(pedido, recebimento)` depois, com o pedido travado.

O robô de entradas e a conciliação não classificam.
"""

from django.db.models import Max
from django.utils import timezone

from compras import consultas
from compras import situacao as regra
from compras.models import ClassificacaoPedido, PedidoCompra

Tipo = ClassificacaoPedido.Tipo


def _ultimas(ids: list[int]) -> dict[int, ClassificacaoPedido]:
    """A última classificação de cada pedido, em poucas consultas por bloco."""
    ultimas: dict[int, ClassificacaoPedido] = {}
    for bloco in consultas._em_blocos(ids):
        maiores = (
            ClassificacaoPedido.objects.filter(pedido_id__in=bloco)
            .values("pedido_id")
            .annotate(maior=Max("id"))
            .values_list("maior", flat=True)
        )
        for c in ClassificacaoPedido.objects.filter(pk__in=list(maiores)):
            ultimas[c.pedido_id] = c
    return ultimas


def _tipo(anterior: ClassificacaoPedido | None, nova: regra.Situacao, modo: str) -> str:
    if anterior is None:
        return Tipo.INICIAL
    if anterior.situacao == regra.CONCLUIDO_DEDUZIDO and modo == regra.COMPLETO:
        # A posição completa (PR 4) decidiu sobre a conclusão que só tinha sido deduzida. No modo
        # filtrado, o pedido que volta ao relatório é só uma mudança (US1.11).
        return Tipo.CONFIRMADA if nova.codigo == regra.CONCLUIDO else Tipo.REVISTA
    return Tipo.MUDOU


def _nova(pedido, sit, anterior, momento, **causa) -> ClassificacaoPedido:
    return ClassificacaoPedido(
        pedido_id=pedido.pk,
        momento=momento,
        situacao=sit.codigo,
        origem=sit.origem,
        anterior=anterior.situacao if anterior else "",
        tipo=_tipo(anterior, sit, consultas.modo_do_exercicio(pedido.exercicio)),
        **causa,
    )


def _diferentes(pedidos, momento, **causa) -> list[ClassificacaoPedido]:
    situacoes = consultas.situacoes_dos_pedidos(pedidos)
    ultimas = _ultimas([p.pk for p in pedidos])
    novas = []
    for pedido in pedidos:
        sit, anterior = situacoes[pedido.pk], ultimas.get(pedido.pk)
        if anterior is not None and anterior.situacao == sit.codigo:
            continue
        novas.append(_nova(pedido, sit, anterior, momento, **causa))
    return novas


def registrar(exercicio: int, importacao) -> int:
    """Depois da importação aceita, na transação dela: grava a classificação de cada pedido do
    exercício que mudou, e a `INICIAL` de cada um que ainda não tem nenhuma. Devolve quantas.

    Trava os pedidos do exercício (a trava dos serviços de recebimento), para nenhum serviço
    classificar um pedido entre o cálculo e a gravação, e grava com o instante de agora: a
    classificação que um serviço gravou durante o download fica antes desta, como a causa dela."""
    pedidos = list(
        PedidoCompra.objects.select_for_update().filter(exercicio=exercicio).order_by("pk")
    )
    novas = _diferentes(pedidos, timezone.now(), importacao=importacao)
    ClassificacaoPedido.objects.bulk_create(novas, batch_size=1000)
    return len(novas)


def garantir_inicial(pedido: PedidoCompra, recebimento) -> None:
    """Antes de um serviço de recebimento mudar o pedido: o pedido sem classificação (legado, ou
    de antes da primeira importação depois da implantação) ganha a `INICIAL` com a situação de
    antes, para a comparação de depois ter a anterior."""
    if ClassificacaoPedido.objects.filter(pedido=pedido).exists():
        return
    sit = consultas.situacoes_dos_pedidos([pedido])[pedido.pk]
    _nova(pedido, sit, None, timezone.now(), recebimento=recebimento).save()


def registrar_pedido(pedido: PedidoCompra, recebimento) -> ClassificacaoPedido | None:
    """No fim do serviço de recebimento, com o pedido travado: grava a classificação só se a
    situação mudou (na prática, só no pedido ausente da importação)."""
    pedido = PedidoCompra.objects.get(pk=pedido.pk)  # a posição de agora, dentro da trava
    novas = _diferentes([pedido], timezone.now(), recebimento=recebimento)
    for nova in novas:
        nova.save()
    return novas[0] if novas else None
