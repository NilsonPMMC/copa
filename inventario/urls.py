# Em inventario/urls.py

from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import ItemInventarioViewSet, MovimentacaoViewSet, EmprestimoViewSet, RelatorioEstoqueExcelView

# Cria um roteador e registra nosso ViewSet com ele.
router = DefaultRouter()
router.register(r'inventario', ItemInventarioViewSet, basename='iteminventario')
router.register(r'movimentacoes', MovimentacaoViewSet, basename='movimentacao')
router.register(r'emprestimos', EmprestimoViewSet, basename='emprestimo')

# As URLs da API são determinadas automaticamente pelo roteador.
urlpatterns = [
    path('relatorio/estoque/', RelatorioEstoqueExcelView.as_view(), name='relatorio-estoque'),
    path('', include(router.urls)),
]