"""A linha do tempo do pedido de compra (spec 016, research R11): ordem, blocos e cursor. Puro, sem
ORM: `compras.consultas.eventos_do_pedido` lê as fontes e monta os `Evento`.

A ordem é a da chave `(data, so_data, hora, ordem_do_tipo, id)`, decrescente (contrato
`linha-do-tempo.md`): o evento só com data (a entrada de fora, pela `DATAE`) conta como do fim do
dia e fica acima dos eventos com hora do mesmo dia; `ordem_do_tipo` desempata eventos do mesmo
instante; `id` é o da linha de origem, ou o par `(importação, item)` nos eventos agrupados.
"""

from dataclasses import dataclass
from datetime import date, time

from django.core import signing

TAMANHO_BLOCO = 100
SALT = "compras.historico"

# A ordem da tabela do contrato: no mesmo instante, o tipo mais adiante aparece em cima.
TIPOS = (
    "visto",
    "legado",
    "posicao_inicial",
    "mudanca",
    "saiu",
    "voltou",
    "item_ausente",
    "item_voltou",
    "excluido",
    "classificacao",
    "preparado",
    "alterado",
    "cancelado",
    "tentativa",
    "informado",
    "lancado_manual",
    "conferencia",
    "fora",
    "trava",
    "destrava",
)
ORDEM_DO_TIPO = {tipo: i for i, tipo in enumerate(TIPOS)}


@dataclass(frozen=True)
class Evento:
    data: date
    hora: time | None  # None: só a data (fim do dia)
    tipo: str
    id: tuple[int, ...]
    texto: str
    detalhe: str = ""
    link: str = ""

    @property
    def chave(self) -> tuple:
        return chave(self.data, self.hora, self.tipo, self.id)


def chave(data: date, hora: time | None, tipo: str, ident: tuple[int, ...]) -> tuple:
    so_data = 1 if hora is None else 0
    return (data, so_data, hora or time.min, ORDEM_DO_TIPO[tipo], tuple(ident))


def cortar(
    eventos: list[Evento], antes: tuple | None = None, tamanho: int = TAMANHO_BLOCO
) -> tuple[list[Evento], tuple | None]:
    """Os `tamanho` eventos mais recentes abaixo do cursor `antes` e a chave do último, se há
    mais. Quem chama garante que cada fonte trouxe ao menos `tamanho + 1` eventos abaixo do cursor
    (ou todos): assim nenhum fica de fora."""
    abaixo = [e for e in eventos if antes is None or e.chave < antes]
    abaixo.sort(key=lambda e: e.chave, reverse=True)
    bloco = abaixo[:tamanho]
    return bloco, (bloco[-1].chave if len(abaixo) > tamanho else None)


def cursor(chave_: tuple) -> str:
    data, so_data, hora, ordem, ident = chave_
    return signing.dumps(
        [data.isoformat(), so_data, hora.isoformat(), ordem, list(ident)], salt=SALT, compress=True
    )


def ler_cursor(texto: str) -> tuple:
    """A chave assinada pelo `cursor`. Qualquer coisa diferente é `ValueError`."""
    try:
        data, so_data, hora, ordem, ident = signing.loads(texto or "", salt=SALT)
        return (
            date.fromisoformat(data),
            int(so_data),
            time.fromisoformat(hora),
            int(ordem),
            tuple(int(i) for i in ident),
        )
    except (signing.BadSignature, TypeError, ValueError) as erro:
        raise ValueError("cursor inválido") from erro
