"""Mede o tempo das operações da lista e do pedido de compra (spec 016, P7, tarefa T053).

Fora da suíte. Contra um servidor já no ar (nunca o SCPI), com uma sessão autenticada por cliente
(o login pelo formulário de /painel/entrar/, como exige o django-axes): aquecimento, depois N
clientes simultâneos e pelo menos `--respostas` respostas medidas por operação, da requisição até o
fim da resposta. Imprime p50, p95 e máximo por operação, os erros e, nas listas, se algum pedido se
perdeu ou repetiu entre as páginas.

    uv run python scripts/medir_compras.py --url http://127.0.0.1:8000 --usuario <matrícula> \\
        --nf 500000 --pedido <pk> --esperado <pedidos do exercício>

`--esperado` é obrigatório: o total de pedidos do exercício corrente que o filtro Todos deve listar,
os que já existiam mais os da carga, menos os só de serviços (todo item `800.`) sem trava aberta nem
recebimento aberto, que a lista exclui (`contracts/lista.md`); sem ele não se prova que nada se
perdeu entre as páginas.

A senha vem de --senha ou da variável MEDIR_SENHA. Critério de P7: p95 ≤ 2,0 s em cada operação,
sem erro. Com `--pedido` (o da carga, com 5.000 eventos), mede também a primeira abertura da linha
do tempo e o bloco seguinte, e confere que os blocos trazem todos os eventos sem repetição: o
`--eventos` é o total exato que o `carga_historico.py` imprime (os sintéticos mais os que o pedido
já tinha).
"""

from __future__ import annotations

import argparse
import http.cookiejar
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

LIMITE_P95_S = 2.0
RE_CSRF = re.compile(r'name="csrfmiddlewaretoken" value="([^"]+)"')
RE_PEDIDO = re.compile(r'href="[^"]*/compras/pedidos/(\d+)/"')
RE_PROXIMO = re.compile(r'hx-get="([^"]*/historico/\?antes=[^"]+)"')
RE_EVENTO = re.compile(r'<li class="linha-tempo-evento"[^>]* data-evento="([^"]+)"')


class Cliente:
    def __init__(self, base: str, usuario: str, senha: str):
        self.base = base.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.abrir = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        ).open
        pagina = self.abrir(f"{self.base}/painel/entrar/").read().decode()
        token = RE_CSRF.search(pagina).group(1)
        dados = urllib.parse.urlencode(
            {"username": usuario, "password": senha, "csrfmiddlewaretoken": token}
        ).encode()
        requisicao = urllib.request.Request(
            f"{self.base}/painel/entrar/", data=dados, headers={"Referer": self.base}
        )
        resposta = self.abrir(requisicao)
        if "/painel/entrar/" in resposta.geturl():
            raise SystemExit("O login falhou: confira a matrícula e a senha.")

    def get(self, caminho: str) -> tuple[float, int, str]:
        inicio = time.perf_counter()
        try:
            resposta = self.abrir(f"{self.base}{caminho}")
            corpo = resposta.read().decode()
            status = resposta.status
        except urllib.error.HTTPError as erro:
            corpo, status = "", erro.code
        return time.perf_counter() - inicio, status, corpo


def operacoes(args) -> dict[str, str]:
    lista = "/painel/compras/"
    ops = {
        "lista padrão": lista,
        # Em Todos: os pedidos da NF repetida da carga estão fora do relatório filtrado.
        "busca por NF repetida": f"{lista}?"
        + urllib.parse.urlencode({"q": args.nf, "filtro": "todos", "exercicio": "todos"}),
        "vazia com contagem": f"{lista}?"
        + urllib.parse.urlencode({"q": args.vazia, "filtro": "anulados"}),
    }
    if args.pedido:
        ops["abertura do pedido"] = f"{lista}pedidos/{args.pedido}/"
    return ops


def caminho_do_bloco(cliente, args) -> str | None:
    """O "Ver eventos anteriores" da página do pedido: o bloco seguinte da linha do tempo."""
    _, _, corpo = cliente.get(f"/painel/compras/pedidos/{args.pedido}/")
    achado = RE_PROXIMO.search(corpo)
    return html_unescape(achado.group(1)) if achado else None


def html_unescape(texto: str) -> str:
    import html

    return html.unescape(texto)


def blocos_sem_perda(cliente, args) -> tuple[bool, str]:
    """Percorre a linha do tempo inteira pelos botões e confere a identidade de cada evento
    (`data-evento`): nenhum cursor nem evento se repete, e os distintos chegam ao mínimo."""
    _, status, corpo = cliente.get(f"/painel/compras/pedidos/{args.pedido}/")
    eventos: set[str] = set()
    blocos, vistos = 0, set()
    while status == 200:
        blocos += 1
        for evento in RE_EVENTO.findall(corpo):
            if evento in eventos:
                return False, f"evento {evento} repetido no bloco {blocos}"
            eventos.add(evento)
        achado = RE_PROXIMO.search(corpo)
        if not achado:
            break
        caminho = html_unescape(achado.group(1))
        if caminho in vistos:
            return False, f"cursor repetido no bloco {blocos}"
        vistos.add(caminho)
        _, status, corpo = cliente.get(caminho)
    ok = status == 200 and len(eventos) == args.eventos
    return ok, f"{len(eventos)} eventos distintos em {blocos} blocos (esperados {args.eventos})"


def paginas_sem_perda(cliente: Cliente, caminho: str, esperado: int) -> tuple[bool, str]:
    """Percorre as páginas de `filtro=todos` e confere que nenhum pedido se repete nem falta. Uma
    página que não responde 200 interrompe o percurso e reprova, e o número de pedidos
    distintos tem de bater."""
    vistos: list[str] = []
    pagina = 1
    erro = ""
    while True:
        _, status, corpo = cliente.get(f"{caminho}&pagina={pagina}")
        if status != 200:
            erro = f"página {pagina} respondeu {status}"
            break
        achados = RE_PEDIDO.findall(corpo)
        if not achados:
            if pagina > 1:
                erro = f"página {pagina} veio sem pedidos"
            break
        vistos.extend(achados)
        if f"pagina={pagina + 1}" not in corpo:
            break
        pagina += 1
    distintos = len(set(vistos))
    repetidos = len(vistos) - distintos
    ok = not erro and not repetidos and distintos == esperado
    texto = f"{distintos} pedidos distintos em {pagina} páginas, {repetidos} repetidos"
    texto += f" (esperados {esperado})"
    if erro:
        texto += f"; {erro}"
    return ok, texto


def medir(args) -> int:
    senha = args.senha or os.environ.get("MEDIR_SENHA")
    if not senha:
        raise SystemExit("Informe a senha (--senha ou MEDIR_SENHA).")
    clientes = [Cliente(args.url, args.usuario, senha) for _ in range(args.clientes)]
    ops = operacoes(args)
    if args.pedido:
        bloco = caminho_do_bloco(clientes[0], args)
        if bloco is None:
            raise SystemExit(
                "O pedido não tem o botão do bloco seguinte: rode a carga com eventos."
            )
        ops["linha do tempo: bloco seguinte"] = bloco
    for caminho in ops.values():  # aquecimento
        for cliente in clientes:
            cliente.get(caminho)
    falhou = False
    for nome, caminho in ops.items():
        por_cliente = -(-args.respostas // args.clientes)

        def rodar(cliente, caminho=caminho, vezes=por_cliente):
            return [cliente.get(caminho)[:2] for _ in range(vezes)]

        with ThreadPoolExecutor(args.clientes) as executor:
            resultados = [r for lote in executor.map(rodar, clientes) for r in lote]
        tempos = sorted(t for t, _ in resultados)
        erros = sum(1 for _, status in resultados if status != 200)
        p95 = tempos[max(0, int(len(tempos) * 0.95) - 1)]
        ok = p95 <= LIMITE_P95_S and not erros
        falhou |= not ok
        print(
            f"{nome:28} n={len(tempos):4} p50={statistics.median(tempos):.3f}s "
            f"p95={p95:.3f}s máx={tempos[-1]:.3f}s erros={erros} {'OK' if ok else 'ACIMA'}"
        )
    # A busca por NF só vale se achou a NF em pedidos de fornecedores diferentes (a carga a repete).
    _, status, corpo = clientes[0].get(ops["busca por NF repetida"])
    achados = len(set(RE_PEDIDO.findall(corpo)))
    nf_ok = status == 200 and achados >= args.nf_minimo
    print(f"Busca por NF {args.nf}: {achados} pedidos (mínimo {args.nf_minimo}) "
          f"{'OK' if nf_ok else 'FALHOU'}")  # fmt: skip
    falhou |= not nf_ok
    ok, texto = paginas_sem_perda(clientes[0], "/painel/compras/?filtro=todos", args.esperado)
    print(f"Todos, sem perda nem repetição: {texto} {'OK' if ok else 'FALHOU'}")
    falhou |= not ok
    if args.pedido:
        ok, texto = blocos_sem_perda(clientes[0], args)
        print(f"Linha do tempo em blocos: {texto} {'OK' if ok else 'FALHOU'}")
        falhou |= not ok
    return 1 if falhou else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--usuario", required=True)
    parser.add_argument("--senha")
    parser.add_argument("--clientes", type=int, default=5)
    parser.add_argument("--respostas", type=int, default=100)
    parser.add_argument("--nf", default="500000")
    parser.add_argument(
        "--nf-minimo", type=int, default=2, help="pedidos que a busca pela NF tem de achar"
    )
    parser.add_argument("--vazia", default="FORNECEDOR SINTÉTICO")
    parser.add_argument(
        "--pedido", type=int, help="pk de um pedido para medir a abertura e a linha do tempo"
    )
    parser.add_argument(
        "--eventos",
        type=int,
        help="total exato de eventos do pedido, como a carga imprime (obrigatório com --pedido)",
    )
    parser.add_argument(
        "--esperado",
        type=int,
        required=True,
        help="quantos pedidos o filtro Todos deve listar, sem os só de serviços sem pendência",
    )
    args = parser.parse_args()
    if args.pedido is not None and args.eventos is None:
        parser.error("--pedido exige --eventos com o total exato que a carga imprimiu")
    return medir(args)


if __name__ == "__main__":
    sys.exit(main())
