from django.http import HttpResponse
from rest_framework.views import APIView
from openpyxl import Workbook
from openpyxl.drawing.image import Image as OpenpyxlImage
from openpyxl.styles import Font, Alignment
from io import BytesIO
from PIL import Image as PillowImage
import datetime
from rest_framework import viewsets, filters, status
from rest_framework.response import Response
from rest_framework.decorators import action
from django.views.generic import TemplateView
from django.utils import timezone
from django.db import transaction
from .models import ItemInventario, Movimentacao, Emprestimo
from .serializers import ItemInventarioSerializer, MovimentacaoSerializer, EmprestimoSerializer

class ItemInventarioViewSet(viewsets.ModelViewSet):
    """
    Endpoint da API que permite que os itens do inventário sejam vistos ou editados.
    """
    queryset = ItemInventario.objects.all()
    serializer_class = ItemInventarioSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ['nome', 'sku']

class MovimentacaoViewSet(viewsets.ModelViewSet):
    """
    Endpoint da API para criar e listar movimentações de estoque.
    A criação de uma movimentação atualiza o saldo do item correspondente.
    """
    queryset = Movimentacao.objects.all()
    serializer_class = MovimentacaoSerializer

    @transaction.atomic
    def perform_create(self, serializer):
        if self.request.user.is_authenticated:
            movimentacao = serializer.save(usuario=self.request.user)
        else:
            movimentacao = serializer.save()

        item = movimentacao.item
        quantidade = movimentacao.quantidade
        tipo = movimentacao.tipo

        if tipo in [Movimentacao.TipoMovimentacao.ENTRADA, Movimentacao.TipoMovimentacao.DEVOLUCAO]:
            item.quantidade += quantidade
        elif tipo in [Movimentacao.TipoMovimentacao.BAIXA, Movimentacao.TipoMovimentacao.EMPRESTIMO]:
            if item.quantidade < quantidade:
                raise serializers.ValidationError(f"Estoque insuficiente. Saldo atual: {item.quantidade}")
            item.quantidade -= quantidade

        item.save()

class EmprestimoViewSet(viewsets.ModelViewSet):
    """
    Endpoint da API para criar e listar empréstimos.
    A criação de um empréstimo automaticamente cria uma movimentação de saída.
    """
    queryset = Emprestimo.objects.all()
    serializer_class = EmprestimoSerializer
    
    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = serializer.validated_data['item']
        quantidade_emprestada = serializer.validated_data['quantidade_emprestada']
        
        movimentacao_data = {
            'item': item.pk,
            'tipo': Movimentacao.TipoMovimentacao.EMPRESTIMO,
            'quantidade': quantidade_emprestada,
            'observacao': f"Saída para empréstimo para: {serializer.validated_data['responsavel']}"
        }
        mov_serializer = MovimentacaoSerializer(data=movimentacao_data)
        mov_serializer.is_valid(raise_exception=True)
        
        try:
            mov_viewset = MovimentacaoViewSet()
            mov_viewset.request = request 
            mov_viewset.perform_create(mov_serializer)
        except serializers.ValidationError as e:
             return Response(e.detail, status=status.HTTP_400_BAD_REQUEST)
             
        emprestimo = serializer.save()

        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def devolver(self, request, pk=None):
        """
        Processa a devolução (parcial ou total) de um empréstimo.
        Espera um JSON no corpo da requisição: {'quantidade': <numero>}
        """
        emprestimo = self.get_object()
        
        quantidade_a_devolver = request.data.get('quantidade', emprestimo.quantidade_pendente)

        if not isinstance(quantidade_a_devolver, int) or quantidade_a_devolver <= 0:
            return Response({'error': 'A quantidade deve ser um número positivo.'}, status=status.HTTP_400_BAD_REQUEST)

        if quantidade_a_devolver > emprestimo.quantidade_pendente:
            return Response(
                {'error': f'Quantidade inválida. Restam apenas {emprestimo.quantidade_pendente} itens para devolver.'},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        emprestimo.quantidade_devolvida += quantidade_a_devolver
        emprestimo.data_devolucao = timezone.now()
        
        if emprestimo.quantidade_pendente == 0:
            emprestimo.status = Emprestimo.StatusEmprestimo.DEVOLVIDO

        emprestimo.save()
        
        movimentacao_data = {
            'item': emprestimo.item.pk,
            'tipo': Movimentacao.TipoMovimentacao.DEVOLUCAO,
            'quantidade': quantidade_a_devolver,
            'observacao': f"Devolução (parcial/total) de: {emprestimo.responsavel}"
        }
        mov_serializer = MovimentacaoSerializer(data=movimentacao_data)
        mov_serializer.is_valid(raise_exception=True)
        mov_viewset = MovimentacaoViewSet()
        mov_viewset.request = request
        mov_viewset.perform_create(mov_serializer)

        return Response(self.get_serializer(emprestimo).data)

class RelatorioEstoqueExcelView(APIView):
    """
    Gera e serve um relatório de inventário completo em formato .xlsx.
    """
    def get(self, request, *args, **kwargs):
        # 1. Cria um Workbook (um arquivo Excel) em memória
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Inventário da Copa"

        # 2. Define o Cabeçalho do Relatório
        data_atual = datetime.datetime.now().strftime("%d/%m/%Y")
        sheet['A1'] = f"CONTROLE DE INVENTÁRIO DA COPA - {data_atual}"
        sheet.merge_cells('A1:H1')
        # Estilização do cabeçalho
        header_font = Font(bold=True, size=16)
        center_alignment = Alignment(horizontal='center', vertical='center')
        sheet['A1'].font = header_font
        sheet['A1'].alignment = center_alignment
        sheet.row_dimensions[1].height = 30

        # 3. Define os Títulos das Colunas
        colunas = ["Foto", "Item", "Entradas", "Perdas", "Emprestado", "Para Quem", "Estoque na Copa", "Estoque Total"]
        sheet.append(colunas)
        for cell in sheet[2]:
            cell.font = Font(bold=True)
        sheet.row_dimensions[2].height = 20

        # 4. Define a largura das colunas
        sheet.column_dimensions['A'].width = 15 # Foto
        sheet.column_dimensions['B'].width = 30 # Item
        sheet.column_dimensions['C'].width = 12 # Entradas
        sheet.column_dimensions['D'].width = 12 # Perdas
        sheet.column_dimensions['E'].width = 12 # Emprestado
        sheet.column_dimensions['F'].width = 30 # Para Quem
        sheet.column_dimensions['G'].width = 18 # Estoque na Copa
        sheet.column_dimensions['H'].width = 18 # Estoque Total

        # 5. Preenche os dados, item por item
        itens = ItemInventario.objects.all().order_by('nome')
        linha_atual = 3

        for item in itens:
            # Calcula os totais de movimentação
            entradas = sum(mov.quantidade for mov in item.movimentacoes.filter(tipo='ENTRADA'))
            perdas = sum(mov.quantidade for mov in item.movimentacoes.filter(tipo='BAIXA'))

            # Calcula os totais de empréstimos ativos
            emprestimos_ativos = item.emprestimos.filter(status='ATIVO')
            total_emprestado = sum(emp.quantidade_pendente for emp in emprestimos_ativos)
            responsaveis = ", ".join([emp.responsavel for emp in emprestimos_ativos])

            estoque_na_copa = item.quantidade
            estoque_total = estoque_na_copa + total_emprestado

            # Adiciona a imagem
            if item.foto:
                try:
                    # Abre a imagem com Pillow para redimensionar
                    img = PillowImage.open(item.foto.path)
                    img.thumbnail((90, 90)) # Redimensiona para 90x90 pixels

                    # Salva a imagem redimensionada em um buffer de memória
                    img_buffer = BytesIO()
                    img.save(img_buffer, format='PNG')

                    # Adiciona a imagem do buffer ao Excel
                    img_for_excel = OpenpyxlImage(img_buffer)
                    sheet.add_image(img_for_excel, f'A{linha_atual}')
                    sheet.row_dimensions[linha_atual].height = 75 # Altura da linha em pontos
                except FileNotFoundError:
                    sheet[f'A{linha_atual}'] = "Imagem não encontrada"

            # Preenche as outras colunas
            dados_linha = [
                "", # Deixa a célula da foto vazia de texto
                item.nome,
                entradas,
                perdas,
                total_emprestado,
                responsaveis,
                estoque_na_copa,
                estoque_total,
            ]
            sheet.append(dados_linha)
            linha_atual += 1

        # 6. Salva o arquivo Excel em um buffer de memória
        buffer = BytesIO()
        workbook.save(buffer)
        buffer.seek(0)

        # 7. Cria a resposta HTTP, servindo o arquivo
        response = HttpResponse(
            buffer,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="inventario_copa_{data_atual}.xlsx"'
        return response

class HomePageView(TemplateView):
    template_name = "index.html"