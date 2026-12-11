from django.contrib import admin

from catalogo.admin import SoLeituraAdmin

from .models import (
    AlteracaoRecebimento,
    ClassificacaoPedido,
    ExtracaoEntradas,
    ItemEntradaOficial,
    ItemPedidoCompra,
    MudancaItemPedido,
    PedidoCompra,
    RequisicaoEntradaOficial,
    TransicaoPedido,
)


class ItemPedidoCompraInline(admin.TabularInline):
    model = ItemPedidoCompra
    extra = 0
    can_delete = False
    fields = (
        "item",
        "codigo",
        "unidade",
        "controle",
        "quantidade",
        "anulado",
        "ja_entrou",
        "pedida",
        "saldo_scpi",
        "ausente_desde",
    )

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(PedidoCompra)
class PedidoCompraAdmin(SoLeituraAdmin):
    list_display = (
        "rotulo",
        "data",
        "fornecedor_codigo",
        "fornecedor_nome",
        "exercicio",
        "ausente_desde",
    )
    list_filter = ("exercicio",)
    search_fields = ("numero", "fornecedor_codigo", "fornecedor_nome", "itens__codigo")
    list_select_related = ("ausente_desde",)
    inlines = [ItemPedidoCompraInline]


@admin.register(ExtracaoEntradas)
class ExtracaoEntradasAdmin(SoLeituraAdmin):
    list_display = ("importacao", "motivo", "execucao", "requisicoes", "maior_requisicao")
    list_filter = ("motivo",)
    list_select_related = ("importacao", "execucao")
    exclude = ("arquivo",)


class ItemEntradaOficialInline(admin.TabularInline):
    model = ItemEntradaOficial
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(RequisicaoEntradaOficial)
class RequisicaoEntradaOficialAdmin(SoLeituraAdmin):
    list_display = (
        "requisicao",
        "data_entrada",
        "fornecedor_codigo",
        "nf",
        "recebimento_observado",
        "extracao",
    )
    search_fields = ("requisicao", "nf", "recebimento_observado", "fornecedor_codigo")
    list_select_related = ("extracao__importacao",)
    inlines = [ItemEntradaOficialInline]


# Linha do tempo (spec 016, PR 2): registros só de inserção, consulta pelo pedido.


@admin.register(MudancaItemPedido)
class MudancaItemPedidoAdmin(SoLeituraAdmin):
    list_display = ("pedido", "item", "campo", "antes", "depois", "momento")
    list_filter = ("campo",)
    search_fields = ("pedido__numero",)
    list_select_related = ("pedido", "item__pedido")


@admin.register(TransicaoPedido)
class TransicaoPedidoAdmin(SoLeituraAdmin):
    list_display = ("pedido", "tipo", "item", "momento")
    list_filter = ("tipo",)
    search_fields = ("pedido__numero",)
    list_select_related = ("pedido", "item__pedido")


@admin.register(ClassificacaoPedido)
class ClassificacaoPedidoAdmin(SoLeituraAdmin):
    list_display = ("pedido", "tipo", "anterior", "situacao", "origem", "momento")
    list_filter = ("tipo", "situacao")
    search_fields = ("pedido__numero",)
    list_select_related = ("pedido",)


@admin.register(AlteracaoRecebimento)
class AlteracaoRecebimentoAdmin(SoLeituraAdmin):
    list_display = ("recebimento", "tipo", "versao", "autor", "legado", "momento")
    list_filter = ("tipo", "legado")
    list_select_related = ("recebimento", "autor")
