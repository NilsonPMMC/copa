from rest_framework import serializers
from .models import ItemInventario, Movimentacao, Emprestimo

class ItemInventarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = ItemInventario
        fields = [
            'id',
            'nome',
            'sku',
            'foto',
            'quantidade',
            'categoria',
            'fornecedor',
            'localizacao',
            'data_criacao',
            'ultima_atualizacao'
        ]
        read_only_fields = ['id', 'data_criacao', 'ultima_atualizacao']

class MovimentacaoSerializer(serializers.ModelSerializer):
    item_nome = serializers.CharField(source='item.nome', read_only=True)
    class Meta:
        model = Movimentacao
        fields = [
            'id',
            'item',
            'item_nome',
            'tipo',
            'quantidade',
            'observacao',
            'data_movimentacao',
            'usuario',
        ]
        read_only_fields = ['data_movimentacao', 'usuario']

class EmprestimoSerializer(serializers.ModelSerializer):
    item_nome = serializers.CharField(source='item.nome', read_only=True)

    class Meta:
        model = Emprestimo
        fields = [
            'id',
            'item',
            'item_nome',
            'quantidade_emprestada',
            'quantidade_devolvida',
            'responsavel',
            'status',
            'data_emprestimo',
            'data_devolucao',
        ]
        read_only_fields = ['status', 'data_emprestimo', 'data_devolucao']