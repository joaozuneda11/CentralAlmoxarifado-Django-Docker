"""Carga sintética para medir o histórico dos pedidos de compra (spec 016, P7, tarefa T052).

Fora da suíte e só numa cópia de desenvolvimento: recusa rodar com `DEBUG=0` (o banco de produção).
Gera, no exercício corrente, o volume do fim do exercício: pedidos com saldo, pedidos que saíram da
importação com os recebimentos lançados (concluídos e não confirmados), NFs repetidas entre
fornecedores e entradas feitas fora do Central. Os dados são inventados (nenhum nome real).

    uv run python scripts/carga_historico.py --pedidos 3000 --nfs-repetidas 50

Imprime, no fim, uma NF repetida e uma busca sem resultado no filtro atual, para o
`scripts/medir_compras.py`, e o pedido com `--eventos` eventos na linha do tempo (o
`--pedido` da medição).
"""

from __future__ import annotations

import argparse
import os
import random
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

PREFIXO_FORNECEDOR = "9"  # fornecedores 9xxxx: fáceis de achar e de apagar à mão


def main() -> int:
    import django

    django.setup()
    from django.conf import settings

    if not settings.DEBUG:
        print("Recusado: DEBUG=0 (este script só roda numa cópia de desenvolvimento).")
        return 2

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pedidos", type=int, default=3000)
    parser.add_argument("--itens", type=int, default=4, help="itens por pedido")
    parser.add_argument("--nfs-repetidas", type=int, default=50)
    parser.add_argument("--semente", type=int, default=16)
    parser.add_argument(
        "--eventos", type=int, default=5000, help="eventos na linha do tempo de um pedido"
    )
    args = parser.parse_args()
    random.seed(args.semente)
    gerar(args)
    return 0


def gerar(args) -> None:
    from django.contrib.auth import get_user_model
    from django.db import transaction
    from django.db.models import Max
    from django.utils import timezone

    from catalogo.models import Importacao, Material
    from compras.models import (
        EntradaForaDoCentral,
        ExtracaoEntradas,
        ItemEntradaOficial,
        ItemPedidoCompra,
        ItemRecebimento,
        PedidoCompra,
        Recebimento,
        RequisicaoEntradaOficial,
    )

    agora = timezone.now()
    hoje = timezone.localdate()
    ano = hoje.year
    usuario, _ = get_user_model().objects.get_or_create(
        username="carga-016", defaults={"first_name": "Carga", "last_name": "Sintética"}
    )
    with transaction.atomic():
        base = Importacao.objects.create(
            tipo=Importacao.Tipo.PEDIDOS_COMPRA,
            situacao=Importacao.Situacao.SUCESSO,
            inicio=agora - timedelta(days=1),
            fim=agora - timedelta(days=1),
            exercicio=ano,
        )
        atual = Importacao.objects.create(
            tipo=Importacao.Tipo.PEDIDOS_COMPRA,
            situacao=Importacao.Situacao.SUCESSO,
            inicio=agora,
            fim=agora,
            exercicio=ano,
        )
        codigos = [f"9{n // 1000:02d}.{n % 1000:03d}.{n % 997:03d}" for n in range(400)]
        Material.objects.bulk_create(
            [
                Material(
                    codigo=c,
                    nome=f"MATERIAL SINTÉTICO {i}",
                    unidade="UN",
                    estoque=Decimal(random.randint(0, 50)),
                    estoque_em=agora,
                )
                for i, c in enumerate(codigos)
            ],
            ignore_conflicts=True,
        )
        maior = PedidoCompra.objects.filter(exercicio=ano).order_by("-numero").first()
        inicio_numero = (maior.numero if maior else 0) + 1
        pedidos = []
        for n in range(args.pedidos):
            # Um terço sai da importação: o pedido encerrado do fim do exercício.
            ausente = n % 3 == 0
            pedidos.append(
                PedidoCompra(
                    exercicio=ano,
                    ano=ano,
                    numero=inicio_numero + n,
                    data=hoje - timedelta(days=random.randint(1, 300)),
                    fornecedor_codigo=f"{PREFIXO_FORNECEDOR}{n % 400:04d}",
                    fornecedor_nome=f"FORNECEDOR SINTÉTICO {n % 400}",
                    atualizado_por=base if ausente else atual,
                    ausente_desde=atual if ausente else None,
                )
            )
        PedidoCompra.objects.bulk_create(pedidos, batch_size=1000)
        pedidos = list(
            PedidoCompra.objects.filter(
                exercicio=ano, numero__gte=inicio_numero, numero__lt=inicio_numero + args.pedidos
            ).order_by("numero")
        )
        itens = []
        for pedido in pedidos:
            ausente = pedido.ausente_desde_id is not None
            for numero in range(1, args.itens + 1):
                quantidade = Decimal(random.randint(5, 100))
                ja = quantidade if ausente else Decimal(random.randint(0, int(quantidade) - 1))
                itens.append(
                    ItemPedidoCompra(
                        pedido=pedido,
                        item=numero,
                        codigo=random.choice(codigos),
                        unidade="UN",
                        controle="Q",
                        quantidade=quantidade,
                        anulado=Decimal(0),
                        ja_entrou=ja,
                        ja_entrou_anterior=ja,
                        pedida=Decimal(0),
                        saldo_scpi=quantidade - ja,
                        preco=Decimal("1.5"),
                    )
                )
        ItemPedidoCompra.objects.bulk_create(itens, batch_size=2000)

        # Os ausentes: dois terços recebidos inteiros pelo Central (conclusão deduzida), o resto
        # só em parte (não confirmada). Uma NF por recebimento, repetida entre fornecedores nas
        # primeiras `--nfs-repetidas`.
        nf_seq = 700000
        itens_por_pedido: dict[int, list[ItemPedidoCompra]] = {}
        for item in ItemPedidoCompra.objects.filter(pedido__in=pedidos).order_by("item"):
            itens_por_pedido.setdefault(item.pedido_id, []).append(item)
        recebimentos, linhas = [], []
        for i, pedido in enumerate(p for p in pedidos if p.ausente_desde_id is not None):
            nf_seq += 1
            nf = str(500000 + i % args.nfs_repetidas) if i < args.nfs_repetidas * 2 else str(nf_seq)
            recebimento = Recebimento(
                pedido=pedido,
                nf=nf,
                fornecedor_codigo=pedido.fornecedor_codigo,
                chave_nf=f"{pedido.fornecedor_codigo}:{nf}:{pedido.pk}",
                data_recebimento=hoje - timedelta(days=random.randint(0, 60)),
                status=Recebimento.Status.LANCADO,
                requisicao_scpi=f"{(nf_seq % 999999):06d}/{ano % 100:02d}",
                lancado_em=agora,
                via=Recebimento.Via.ROBO,
                visivel_desde=agora,
                preparado_por=usuario,
            )
            recebimentos.append((recebimento, itens_por_pedido.get(pedido.pk, []), i % 3 != 2))
        Recebimento.objects.bulk_create([r for r, _, _ in recebimentos], batch_size=1000)
        # Relidos pela chave: no MySQL 8 o `bulk_create` não devolve as PKs (no MariaDB devolve).
        gravados = Recebimento.objects.in_bulk(
            [r.chave_nf for r, _, _ in recebimentos], field_name="chave_nf"
        )
        recebimentos = [(gravados[r.chave_nf], d, inteiro) for r, d, inteiro in recebimentos]
        for recebimento, do_pedido, inteiro in recebimentos:
            for item in do_pedido:
                quantidade = item.quantidade if inteiro else max(item.quantidade - 1, Decimal(1))
                linhas.append(
                    ItemRecebimento(recebimento=recebimento, item=item, quantidade=quantidade)
                )
        ItemRecebimento.objects.bulk_create(linhas, batch_size=2000)

        # Algumas entradas feitas fora do Central, com NF.
        imp = Importacao.objects.create(
            tipo=Importacao.Tipo.ENTRADAS, situacao=Importacao.Situacao.SUCESSO, inicio=agora
        )
        extracao = ExtracaoEntradas.objects.create(importacao=imp, motivo="MANUAL")
        # Números livres no exercício: rodar a carga de novo não repete a requisição.
        maiores = [
            modelo.objects.filter(ano=ano).aggregate(m=Max("numero"))["m"] or 0
            for modelo in (RequisicaoEntradaOficial, EntradaForaDoCentral)
        ]
        primeiro = max(900000, *maiores) + 1
        externas = min(200, len(pedidos))
        if primeiro + externas - 1 > 999999:
            # O número da requisição tem seis dígitos ("999999/26").
            raise SystemExit("Sem números livres de requisição neste exercício; use outra cópia.")
        for i, pedido in enumerate(pedidos[:externas]):
            numero = primeiro + i
            requisicao = RequisicaoEntradaOficial.objects.create(
                extracao=extracao,
                requisicao=f"{numero:06d}/{ano % 100:02d}",
                ano=ano,
                numero=numero,
                id_requi=numero,
                data_entrada=hoje - timedelta(days=random.randint(0, 30)),
                data_requisicao=hoje,
                fornecedor_codigo=pedido.fornecedor_codigo,
                nf=str(800000 + i),
                pedido_ano=pedido.ano,
                pedido_numero=pedido.numero,
            )
            item = itens_por_pedido[pedido.pk][0]
            ItemEntradaOficial.objects.create(
                requisicao=requisicao, ordem=1, codigo=item.codigo, unidade="UN", quantidade=1
            )
            EntradaForaDoCentral.objects.create(
                pedido=pedido,
                requisicao=requisicao,
                ano=ano,
                numero=numero,
                visivel_desde=agora,
                itens=[{"codigo": item.codigo, "quantidade": "1"}],
            )
    print(f"{len(pedidos)} pedidos, {len(itens)} itens, {len(recebimentos)} recebimentos lançados.")
    if args.eventos:
        alvo = pedidos[0]
        antes = eventos_existentes(alvo)
        linha_do_tempo(alvo, itens_por_pedido[alvo.pk], args.eventos, atual)
        total = antes + args.eventos
        print(
            f"Pedido com {total} eventos na linha do tempo ({args.eventos} sintéticos): "
            f"--pedido {alvo.pk} --eventos {total}"
        )
    print("NF repetida entre fornecedores: 500000")
    print('Busca vazia no filtro atual, com a contagem: q="FORNECEDOR SINTÉTICO", filtro=anulados')


def eventos_existentes(pedido) -> int:
    """Os eventos do pedido antes dos sintéticos (visto, recebimentos, entrada de fora...), para o
    total exato que o `medir_compras.py` confere: são poucos, contados pelos blocos de agora."""
    from compras.consultas import eventos_do_pedido

    total, antes = 0, None
    while True:
        bloco, antes = eventos_do_pedido(pedido, antes)
        total += len(bloco)
        if antes is None:
            return total


def linha_do_tempo(pedido, itens, total: int, importacao) -> None:
    """`total` eventos no pedido, das fontes gravadas pela importação: mudanças de item (um evento
    por importação e item, com dois campos), saídas e voltas e classificações, espalhados por um
    ano, com empates de instante."""

    from catalogo.models import Importacao
    from compras.models import ClassificacaoPedido, MudancaItemPedido, TransicaoPedido

    # Todos os instantes num ano antes da importação atual (a referência dos saldos), qualquer que
    # seja o total: três eventos por instante, com empates.
    fim = importacao.inicio - timedelta(minutes=1)
    inicio = fim - timedelta(days=365)
    passo = (fim - inicio) / max(1, (total + 2) // 3)
    mudancas, transicoes, classificacoes = [], [], []
    importacoes: list = []
    for i in range(total):
        momento = inicio + passo * (i // 3)
        tipo = i % 3
        if tipo == 0:
            # Cada mudança de item precisa da sua importação: a única (item, importação, campo). No
            # instante da mudança (antes da carga atual) e no exercício do pedido: a última
            # importação continua a da carga, e as reservas da medição não mudam.
            imp = Importacao.objects.create(
                tipo=Importacao.Tipo.PEDIDOS_COMPRA,
                situacao=Importacao.Situacao.SUCESSO,
                inicio=momento,
                fim=momento,
                exercicio=pedido.exercicio,
            )
            importacoes.append(imp)
            item = itens[i % len(itens)]
            for campo, antes, depois in (("ja_entrou", i, i + 1), ("saldo", i + 1, i)):
                mudancas.append(
                    MudancaItemPedido(
                        item=item,
                        pedido=pedido,
                        importacao=imp,
                        momento=momento,
                        campo=campo,
                        antes=antes,
                        depois=depois,
                    )
                )
        elif tipo == 1:
            transicoes.append(
                TransicaoPedido(
                    pedido=pedido,
                    importacao=importacao,
                    momento=momento,
                    tipo=("SAIU", "VOLTOU")[(i // 3) % 2],
                )
            )
        else:
            classificacoes.append(
                ClassificacaoPedido(
                    pedido=pedido,
                    importacao=importacao,
                    momento=momento,
                    situacao="com_saldo",
                    origem="scpi",
                    anterior="nao_confirmada",
                    tipo="MUDOU",
                )
            )
    MudancaItemPedido.objects.bulk_create(mudancas, batch_size=1000)
    TransicaoPedido.objects.bulk_create(transicoes, batch_size=1000)
    ClassificacaoPedido.objects.bulk_create(classificacoes, batch_size=1000)


if __name__ == "__main__":
    raise SystemExit(main())
