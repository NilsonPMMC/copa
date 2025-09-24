from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User 

class ItemInventario(models.Model):
    """
    Representa um item único no inventário.
    """
    nome = models.CharField(max_length=255, unique=True, help_text="Nome do produto. Ex: Taça de Vidro 300ml")
    sku = models.CharField(max_length=100, unique=True, blank=True, null=True, help_text="Código de barras ou SKU, se aplicável.")
    quantidade = models.PositiveIntegerField(default=0, help_text="Quantidade atual em estoque.")    
    foto = models.ImageField(upload_to='fotos_inventario/', blank=True, null=True, help_text="Foto do item.")
    categoria = models.CharField(max_length=100, blank=True, help_text="Ex: Cozinha, Eletrônicos, etc.")
    fornecedor = models.CharField(max_length=150, blank=True)
    localizacao = models.CharField(max_length=100, blank=True, help_text="Ex: Prateleira A-3, Galpão 2")
    data_criacao = models.DateTimeField(auto_now_add=True)
    ultima_atualizacao = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.nome} ({self.quantidade} em estoque)"

    def save(self, *args, **kwargs):
        self.ultima_atualizacao = timezone.now()
        super().save(*args, **kwargs)

    class Meta:
        verbose_name = "Item de Inventário"
        verbose_name_plural = "Itens de Inventário"
        ordering = ['nome']

class Movimentacao(models.Model):
    
    # Definimos os tipos de movimentação possíveis
    class TipoMovimentacao(models.TextChoices):
        ENTRADA = 'ENTRADA', 'Entrada'
        BAIXA = 'BAIXA', 'Baixa (Quebra/Perda)'
        EMPRESTIMO = 'EMPRESTIMO', 'Empréstimo'
        DEVOLUCAO = 'DEVOLUCAO', 'Devolução'
        AJUSTE = 'AJUSTE', 'Ajuste Manual'

    # Relacionamento: Cada movimentação pertence a UM item de inventário.
    # Se o item for deletado, todas as suas movimentações também serão.
    item = models.ForeignKey(ItemInventario, on_delete=models.CASCADE, related_name='movimentacoes')
    
    tipo = models.CharField(
        max_length=20,
        choices=TipoMovimentacao.choices,
        default=TipoMovimentacao.ENTRADA
    )
    
    quantidade = models.PositiveIntegerField() # A quantidade da movimentação em si
    data_movimentacao = models.DateTimeField(auto_now_add=True)
    observacao = models.TextField(blank=True, help_text="Ex: 'Quebrou durante a lavagem' ou 'Emprestado para a festa do RH'")
    
    # Para auditoria: quem fez a movimentação? Pode ser nulo se for um ajuste do sistema.
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"{self.get_tipo_display()} de {self.quantidade}x {self.item.nome} em {self.data_movimentacao.strftime('%d/%m/%Y')}"
        
    class Meta:
        verbose_name = "Movimentação de Inventário"
        verbose_name_plural = "Movimentações de Inventário"
        ordering = ['-data_movimentacao']

class Emprestimo(models.Model):

    class StatusEmprestimo(models.TextChoices):
        ATIVO = 'ATIVO', 'Ativo'
        DEVOLVIDO = 'DEVOLVIDO', 'Devolvido'

    item = models.ForeignKey(ItemInventario, on_delete=models.PROTECT, related_name='emprestimos')
    quantidade_emprestada = models.PositiveIntegerField()
    quantidade_devolvida = models.PositiveIntegerField(default=0)
    responsavel = models.CharField(max_length=200, help_text="Nome da pessoa ou setor responsável")
    data_emprestimo = models.DateTimeField(auto_now_add=True)
    data_devolucao = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=StatusEmprestimo.choices, default=StatusEmprestimo.ATIVO)

    @property
    def quantidade_pendente(self):
        return self.quantidade_emprestada - self.quantidade_devolvida

    def __str__(self):
        return f"Empréstimo de {self.quantidade_emprestada}x {self.item.nome} para {self.responsavel} ({self.status})"

    class Meta:
        verbose_name = "Empréstimo"
        verbose_name_plural = "Empréstimos"
        ordering = ['-data_emprestimo']