"""As entregas de um pedido de compra (spec 016, US2): o que entrou pelo Central e fora dele, por
item, e a diferença para o "Já entrou" do SCPI. Puro, sem ORM (research R8, P4).

- Uma linha de Entregas por recebimento **lançado** e por requisição externa ligada ao pedido. O
  cancelado e o que ainda não foi lançado não são entrega (FR-008).
- A entrada externa é atribuída a um item só quando o código dela está num item só do pedido. Com o
  código em mais de um item, a linha diz "Item do pedido não identificado" com os candidatos, não
  muda a última entrada de nenhum deles e a diferença para o SCPI só sai no total do código, se as
  unidades forem conhecidas e iguais (nunca um rateio, nunca uma diferença por item falsa).
- Nenhuma diferença vira entrega, NF ou data.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from compras.regras import CONTROLE_QUANTIDADE
from pedidos.regras import norm_u

ZERO = Decimal(0)
CENTRAL = "central"
FORA = "fora"


@dataclass(frozen=True)
class ItemEntrega:
    id: int
    numero: int
    codigo: str
    unidade: str
    controle: str
    ja_entrou: Decimal


@dataclass(frozen=True)
class RecebimentoEntrega:
    """Um recebimento lançado: `linhas` são (id do item, quantidade)."""

    id: int
    rotulo: str
    data: date
    nf: str
    linhas: tuple[tuple[int, Decimal], ...]


@dataclass(frozen=True)
class ExternaEntrega:
    """Uma requisição feita fora do Central: `linhas` são (código, unidade, quantidade); a unidade
    vazia é desconhecida."""

    requisicao: str
    ordem: tuple[int, int]  # (ano, número), para o desempate
    data: date
    nf: str
    linhas: tuple[tuple[str, str, Decimal], ...]


@dataclass(frozen=True)
class LinhaEntrega:
    codigo: str
    unidade: str
    quantidade: Decimal
    item_numero: int | None  # None: o código não é de um item só
    candidatos: tuple[int, ...] = ()  # os números dos itens com o código, quando mais de um

    @property
    def nao_identificado(self) -> bool:
        return self.item_numero is None


@dataclass(frozen=True)
class Entrega:
    data: date
    origem: str  # CENTRAL ou FORA
    nf: str | None  # None: "Sem NF"
    linhas: tuple[LinhaEntrega, ...]
    recebimento_id: int | None = None
    rotulo: str = ""  # RC-0001 ou o número da requisição externa
    _ordem: tuple = field(default=(), compare=False, repr=False)

    @property
    def do_central(self) -> bool:
        return self.origem == CENTRAL


@dataclass(frozen=True)
class ResumoItem:
    recebido_central: Decimal
    ultima_entrada: date | None
    # "Já entrou" − entregas atribuídas ao item; None sem diferença por item (código ambíguo ou
    # item por valor). Positiva: o SCPI tem entrada que o Central não identifica; negativa: as
    # entregas identificadas passam do "Já entrou".
    diferenca_scpi: Decimal | None

    @property
    def excesso(self) -> Decimal:
        """Quanto as entregas identificadas passam do "Já entrou" (positivo), ou zero."""
        if self.diferenca_scpi is None or self.diferenca_scpi >= ZERO:
            return ZERO
        return -self.diferenca_scpi


@dataclass(frozen=True)
class DiferencaCodigo:
    """A diferença no total de um código repetido no pedido com uma entrada ambígua."""

    codigo: str
    unidade: str
    itens: tuple[int, ...]
    diferenca: Decimal

    @property
    def excesso(self) -> Decimal:
        return -self.diferenca if self.diferenca < ZERO else ZERO


@dataclass(frozen=True)
class Montagem:
    entregas: list[Entrega]
    resumo: dict[int, ResumoItem]
    diferencas_codigo: list[DiferencaCodigo]


def _mesma_unidade(a: str | None, b: str | None) -> bool:
    """As duas unidades são conhecidas e iguais (por `norm_u`)."""
    return bool(a) and bool(b) and norm_u(a) == norm_u(b)


def _maior(a: date | None, b: date | None) -> date | None:
    if a is None:
        return b
    if b is None:
        return a
    return max(a, b)


def montar(
    itens: list[ItemEntrega],
    recebimentos: list[RecebimentoEntrega],
    externas: list[ExternaEntrega],
) -> Montagem:
    por_id = {i.id: i for i in itens}
    por_codigo: dict[str, list[ItemEntrega]] = defaultdict(list)
    for item in sorted(itens, key=lambda i: i.numero):
        por_codigo[norm_u(item.codigo)].append(item)

    recebido: dict[int, Decimal] = defaultdict(Decimal)
    atribuido: dict[int, Decimal] = defaultdict(Decimal)
    ultima: dict[int, date | None] = {}
    entregas: list[Entrega] = []

    for rec in recebimentos:
        linhas = []
        for item_id, quantidade in rec.linhas:
            item = por_id.get(item_id)
            if item is None:
                continue
            recebido[item_id] += quantidade
            atribuido[item_id] += quantidade
            ultima[item_id] = _maior(ultima.get(item_id), rec.data)
            linhas.append(LinhaEntrega(item.codigo, item.unidade, quantidade, item.numero))
        linhas.sort(key=lambda linha: linha.item_numero or 0)
        entregas.append(
            Entrega(
                data=rec.data,
                origem=CENTRAL,
                nf=rec.nf or None,
                linhas=tuple(linhas),
                recebimento_id=rec.id,
                rotulo=rec.rotulo,
                _ordem=(rec.data, 1, rec.id),
            )
        )

    # Código ambíguo → as linhas externas dele, para a diferença no total.
    ambiguas: dict[str, list[tuple[str, Decimal]]] = defaultdict(list)
    # Item com entrada de fora numa unidade diferente (ou desconhecida): a entrega é atribuída,
    # mas a diferença para o "Já entrou" não se calcula (nenhuma conversão entre unidades).
    sem_diferenca: set[int] = set()
    for ext in externas:
        linhas = []
        for codigo, unidade, quantidade in ext.linhas:
            candidatos = por_codigo.get(norm_u(codigo), [])
            if len(candidatos) == 1:
                item = candidatos[0]
                atribuido[item.id] += quantidade
                ultima[item.id] = _maior(ultima.get(item.id), ext.data)
                if not _mesma_unidade(unidade, item.unidade):
                    sem_diferenca.add(item.id)
                linhas.append(LinhaEntrega(codigo, unidade, quantidade, item.numero))
            else:
                if candidatos:
                    ambiguas[norm_u(codigo)].append((unidade, quantidade))
                linhas.append(
                    LinhaEntrega(
                        codigo, unidade, quantidade, None, tuple(i.numero for i in candidatos)
                    )
                )
        entregas.append(
            Entrega(
                data=ext.data,
                origem=FORA,
                nf=ext.nf or None,
                linhas=tuple(linhas),
                rotulo=ext.requisicao,
                _ordem=(ext.data, 0, ext.ordem),
            )
        )

    # Data mais recente primeiro; no mesmo dia, o Central antes de fora; depois, o mais recente.
    entregas.sort(key=lambda e: e._ordem, reverse=True)

    resumo = {}
    for item in itens:
        ambiguo = norm_u(item.codigo) in ambiguas
        diferenca = None
        if item.controle == CONTROLE_QUANTIDADE and not ambiguo and item.id not in sem_diferenca:
            diferenca = item.ja_entrou - atribuido.get(item.id, ZERO)
        resumo[item.id] = ResumoItem(
            recebido_central=recebido.get(item.id, ZERO),
            ultima_entrada=ultima.get(item.id),
            diferenca_scpi=diferenca,
        )

    diferencas = []
    for chave, linhas_externas in ambiguas.items():
        do_codigo = por_codigo[chave]
        unidades = {norm_u(i.unidade) for i in do_codigo}
        unidades_externas = {norm_u(u) for u, _ in linhas_externas}
        if (
            any(i.controle != CONTROLE_QUANTIDADE for i in do_codigo)
            or len(unidades) != 1
            or "" in unidades
            or unidades_externas != unidades
        ):
            continue  # unidades diferentes ou desconhecidas: nenhuma diferença para o código
        total_scpi = sum((i.ja_entrou for i in do_codigo), ZERO)
        total_entregue = sum((atribuido.get(i.id, ZERO) for i in do_codigo), ZERO)
        total_entregue += sum((q for _, q in linhas_externas), ZERO)
        diferencas.append(
            DiferencaCodigo(
                codigo=do_codigo[0].codigo,
                unidade=do_codigo[0].unidade,
                itens=tuple(i.numero for i in do_codigo),
                diferenca=total_scpi - total_entregue,
            )
        )
    return Montagem(entregas=entregas, resumo=resumo, diferencas_codigo=diferencas)
