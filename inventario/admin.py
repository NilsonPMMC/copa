from django.contrib import admin
from .models import ItemInventario, Movimentacao, Emprestimo
from django.utils.html import format_html

@admin.register(ItemInventario)
class ItemInventarioAdmin(admin.ModelAdmin):
    # Mostra uma miniatura da foto na lista de itens
    def foto_miniatura(self, obj):
        if obj.foto:
            return format_html('<img src="{}" width="60" height="60" />', obj.foto.url)
        return "Sem Foto"
    foto_miniatura.short_description = 'Foto'

    list_display = ('foto_miniatura', 'nome', 'sku', 'quantidade', 'categoria', 'ultima_atualizacao')
    search_fields = ('nome', 'sku', 'categoria', 'fornecedor')
    list_filter = ('categoria', 'fornecedor')
    
    fieldsets = (
        ('Informações Principais', {
            'fields': ('nome', 'sku', 'foto')
        }),
        ('Detalhes do Estoque', {
            'fields': ('quantidade', 'categoria', 'fornecedor', 'localizacao')
        }),
    )

    readonly_fields = ('data_criacao', 'ultima_atualizacao')

@admin.register(Movimentacao)
class MovimentacaoAdmin(admin.ModelAdmin):
    list_display = ('item', 'tipo', 'quantidade', 'data_movimentacao', 'usuario', 'observacao')
    list_filter = ('tipo', 'item', 'data_movimentacao')
    search_fields = ('item__nome', 'observacao')

@admin.register(Emprestimo)
class EmprestimoAdmin(admin.ModelAdmin):
    list_display = ('item', 'status', 'responsavel', 'quantidade_emprestada', 'quantidade_devolvida', 'data_emprestimo', 'data_devolucao')
    list_filter = ('status', 'item')
    search_fields = ('item__nome', 'responsavel')