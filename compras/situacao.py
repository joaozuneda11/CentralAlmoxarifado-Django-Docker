"""A situação de um pedido de compra (spec 016): calculada, nunca guardada. Puro, sem ORM.

A lista, a página do pedido e (no PR 2) a linha do tempo usam a mesma regra. A entrada é uma "foto"
do pedido (`FotoPedido`), montada por `compras.consultas.fotos_dos_pedidos`; a saída é a
`Situacao`, com o rótulo e a origem da classificação.

Dois modos (spec 016, "Modos de operação"):

- **filtrado** (a fonte atual, o 07.13 "Apenas com saldo a entregar"): `situacao_filtrada`, com a
  "Conclusão deduzida" de P2 (`decisoes.md`);
- **completo** (só depois da aprovação do 07.13 sem filtro, P6): `situacao_completa`, a matriz de
  P1 na ordem.

"Com saldo" continua decidido como na spec 014: o pedido presente com item `Q` presente e saldo
positivo. A disponibilidade, as travas e a "precisa de conferência" são os subestados de
`compras.consultas.estados_dos_pedidos`, que esta regra não muda (SC-006).
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from compras.regras import CONTROLE_QUANTIDADE, CONTROLE_VALOR

ZERO = Decimal(0)

COM_SALDO = "com_saldo"
CONCLUIDO = "concluido"
CONCLUIDO_DEDUZIDO = "concluido_deduzido"
ANULADO = "anulado"
SUBPEDIDO = "subpedido"
CONTROLE_VALOR_SITUACAO = "controle_valor"
NAO_CONFIRMADA = "nao_confirmada"
EXCLUIDO = "excluido"

ROTULOS = {
    COM_SALDO: "Com saldo",
    CONCLUIDO: "Concluído",
    CONCLUIDO_DEDUZIDO: "Conclusão deduzida",
    ANULADO: "Anulado",
    SUBPEDIDO: "Saldo encerrado com subpedido",
    CONTROLE_VALOR_SITUACAO: "Controle por valor",
    NAO_CONFIRMADA: "Situação final não confirmada",
    EXCLUIDO: "Excluído do SCPI",
}

SUFIXO_MISTO = "quanto aos itens por quantidade"

# Os filtros da lista (research R3) e as situações de cada um.
FILTROS_SITUACAO = {
    "concluidos": frozenset({CONCLUIDO, CONCLUIDO_DEDUZIDO}),
    "anulados": frozenset({ANULADO, EXCLUIDO}),
    "outras": frozenset({SUBPEDIDO, CONTROLE_VALOR_SITUACAO, NAO_CONFIRMADA}),
}

FILTRADO = "filtrado"
COMPLETO = "completo"

ORIGEM_SCPI = "scpi"
ORIGEM_DEDUZIDA = "deduzida"


@dataclass(frozen=True)
class FotoItem:
    """Um item do pedido como o Central o conhece: a última posição do SCPI e o que o Central
    lançou nele."""

    id: int
    numero: int
    codigo: str
    unidade: str
    controle: str  # `Q` ou `T`
    quantidade: Decimal
    anulado: Decimal
    subpedido: Decimal  # QTDPEDIDA (`ItemPedidoCompra.pedida`)
    ja_entrou: Decimal
    saldo_scpi: Decimal
    presente: bool
    recebido_central: Decimal = ZERO  # soma dos itens dos recebimentos LANCADO


@dataclass(frozen=True)
class FotoPedido:
    exercicio: int
    exercicio_atual: int
    presente: bool
    itens: tuple[FotoItem, ...]
    tem_recebimento_aberto: bool = False
    tem_trava: bool = False
    modo: str = FILTRADO
    posicao_em: datetime | None = None  # início da última importação em que o pedido veio
    ausente_em_completa: bool = False  # PR 4: a prova de exclusão de P1
    excluido_em: datetime | None = None


@dataclass(frozen=True)
class Situacao:
    codigo: str
    origem: str  # ORIGEM_SCPI ou ORIGEM_DEDUZIDA
    data_origem: datetime | None = None
    misto: bool = False
    de_outro_exercicio: bool = False
    item_ausente: tuple[int, ...] = field(default=())

    @property
    def rotulo(self) -> str:
        rotulo = ROTULOS[self.codigo]
        if self.misto and self.codigo != COM_SALDO:
            return f"{rotulo} {SUFIXO_MISTO}"
        return rotulo

    @property
    def deduzida(self) -> bool:
        return self.origem == ORIGEM_DEDUZIDA

    @property
    def com_saldo(self) -> bool:
        return self.codigo == COM_SALDO

    @property
    def origem_texto(self) -> str:
        if self.deduzida:
            return "deduzida pelos recebimentos"
        if self.data_origem is None:
            return ""
        return f"posição do SCPI de {self.data_origem:%d/%m/%Y}"


def _itens_q(foto: FotoPedido) -> list[FotoItem]:
    return [i for i in foto.itens if i.controle == CONTROLE_QUANTIDADE]


def _tem_saldo_q(foto: FotoPedido) -> bool:
    return any(i.presente and i.saldo_scpi > ZERO for i in _itens_q(foto))


def _misto(foto: FotoPedido) -> bool:
    controles = {i.controle for i in foto.itens}
    return CONTROLE_QUANTIDADE in controles and CONTROLE_VALOR in controles


def _situacao(foto: FotoPedido, codigo: str, *, origem: str = ORIGEM_SCPI, data=None) -> Situacao:
    return Situacao(
        codigo=codigo,
        origem=origem,
        data_origem=foto.posicao_em if data is None and origem == ORIGEM_SCPI else data,
        misto=_misto(foto),
        de_outro_exercicio=foto.exercicio != foto.exercicio_atual,
        item_ausente=tuple(i.id for i in foto.itens if not i.presente),
    )


def conclusao_deduzida(foto: FotoPedido) -> bool:
    """A regra de P2, inteira (`decisoes.md`). A soma é só a dos recebimentos lançados pelo Central
    em cada linha (a unidade é a da linha); o "Já entrou", as entradas de fora e as de antes do
    Central não entram, o que a deixa conservadora."""
    if foto.presente or foto.tem_recebimento_aberto or not foto.itens:
        return False
    if any(i.controle != CONTROLE_QUANTIDADE for i in foto.itens):
        return False
    if any(i.subpedido != ZERO for i in foto.itens):
        return False
    if not any(i.recebido_central > ZERO for i in foto.itens):
        return False
    return all(i.recebido_central == i.quantidade - i.anulado for i in foto.itens)


def situacao_filtrada(foto: FotoPedido) -> Situacao:
    """O modo filtrado (P2): Com saldo como hoje; ausente com a conclusão deduzida; o resto não é
    confirmado. O pedido presente sem item `Q` com saldo (só pode vir assim com itens zerados ou
    por valor) não é encerramento provado: o relatório filtrado só traz o que tem saldo."""
    if foto.presente:
        if _tem_saldo_q(foto):
            return _situacao(foto, COM_SALDO)
        if foto.itens and not _itens_q(foto):
            return _situacao(foto, CONTROLE_VALOR_SITUACAO)
        return _situacao(foto, NAO_CONFIRMADA)
    if conclusao_deduzida(foto):
        return _situacao(foto, CONCLUIDO_DEDUZIDO, origem=ORIGEM_DEDUZIDA)
    return _situacao(foto, NAO_CONFIRMADA)


def situacao_completa(foto: FotoPedido) -> Situacao:
    """O modo completo (P1): a matriz na ordem, a primeira regra que casa. No pedido misto, a
    matriz vale para os itens `Q` (o rótulo ganha o sufixo)."""
    if foto.ausente_em_completa:  # 1
        return _situacao(foto, EXCLUIDO, data=foto.excluido_em)
    if not foto.presente:
        # Ausente sem a prova de exclusão (antes da primeira posição completa, ou de um CSV).
        return _situacao(foto, NAO_CONFIRMADA)
    if _tem_saldo_q(foto):  # 2
        return _situacao(foto, COM_SALDO)
    if any(not i.presente for i in foto.itens):  # 3
        return _situacao(foto, NAO_CONFIRMADA)
    itens_q = _itens_q(foto)
    if not itens_q:  # 4 (sem item nenhum não prova nada)
        return _situacao(foto, CONTROLE_VALOR_SITUACAO if foto.itens else NAO_CONFIRMADA)
    if any(i.saldo_scpi != ZERO for i in itens_q):
        # Saldo negativo (o SCPI aceita "Já entrou" acima do pedido): não está zerado, P1 não
        # encerra nada.
        return _situacao(foto, NAO_CONFIRMADA)
    # Daqui em diante, todos os `Q` estão presentes e zerados (2 e 3 não casaram).
    if any(i.subpedido > ZERO for i in itens_q):  # 5
        return _situacao(foto, SUBPEDIDO)
    if any(i.ja_entrou > ZERO for i in itens_q):  # 6
        return _situacao(foto, CONCLUIDO)
    if all(i.anulado == i.quantidade for i in itens_q) and any(  # 7
        i.anulado > ZERO for i in itens_q
    ):
        return _situacao(foto, ANULADO)
    return _situacao(foto, NAO_CONFIRMADA)  # 8


def situacao(foto: FotoPedido) -> Situacao:
    return situacao_completa(foto) if foto.modo == COMPLETO else situacao_filtrada(foto)


def no_filtro(sit: Situacao, filtro: str) -> bool:
    """O pedido entra no filtro de situação da lista (`concluidos`, `anulados`, `outras`)?"""
    return sit.codigo in FILTROS_SITUACAO.get(filtro, frozenset())
