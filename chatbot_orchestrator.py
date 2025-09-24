# chatbot_orchestrator.py (versão refatorada para ser um "módulo de lógica")

import requests
from io import BytesIO
import json
import google.generativeai as genai
import datetime
import os

# --- CONFIGURAÇÃO ---
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
DJANGO_BASE_URL = "https://copa.mogidascruzes.sp.gov.br/api/"
DJANGO_INVENTARIO_URL = f"{DJANGO_BASE_URL}inventario/"
DJANGO_MOVIMENTACOES_URL = f"{DJANGO_BASE_URL}movimentacoes/"
DJANGO_EMPRESTIMOS_URL = f"{DJANGO_BASE_URL}emprestimos/"

genai.configure(api_key=GOOGLE_API_KEY, transport='rest')
model = genai.GenerativeModel('gemini-1.5-flash-latest')

# --- FUNÇÕES AUXILIARES (sem alterações) ---

def analisar_comando_com_ia(comando_usuario):
    """Envia o comando do usuário para a IA para extrair intenção e entidades."""
    prompt = f"""
    Você é um assistente de sistema de inventário. Sua tarefa é analisar o comando do usuário e extraí-lo em um formato JSON.
    IMPORTANTE: Sempre normalize o nome do item para sua forma singular.

    As intenções possíveis são: 'consultar_estoque', 'adicionar_item', 'remover_item', 'registrar_emprestimo', 'registrar_devolucao', 'editar_item', 'gerar_relatorio'.
    As entidades possíveis são: 'nome_item', 'quantidade', 'responsavel', 'nome_item_antigo', 'campo_para_editar', 'novo_valor'.

    - Para saber o estoque: 'consultar_estoque'.
    - Para adicionar itens: 'adicionar_item'.
    - Para remover itens (quebra/perda): 'remover_item'.
    - Para emprestar: 'registrar_emprestimo', extraia o 'responsavel'.
    - Para devolver: 'registrar_devolucao', extraia o 'responsavel' e a 'quantidade' se mencionada.
    - Para editar/corrigir/mudar/atualizar um item: 'editar_item'. Extraia o item a ser editado como 'nome_item_antigo', o campo a ser mudado como 'campo_para_editar' (as opções são: nome, sku, categoria, fornecedor, localizacao), e o novo dado como 'novo_valor'.
    - Para remover ou excluir a foto de um item: 'remover_foto'.
    - Para gerar um relatório em excel ou exportar o inventário: 'gerar_relatorio'.

    Exemplo 1: "a Ana devolveu 3 boleiras" -> {{"intent": "registrar_devolucao", "entities": {{"nome_item": "boleira", "responsavel": "Ana", "quantidade": 3}}}}
    Exemplo 2: "corrija o nome 'prato raso' para 'prato principal'" -> {{"intent": "editar_item", "entities": {{"nome_item_antigo": "prato raso", "campo_para_editar": "nome", "novo_valor": "prato principal"}}}}

    Agora, analise o seguinte comando:
    Comando: "{comando_usuario}"
    JSON:
    """
    try:
        print("🤖 Enviando para a IA...")
        response = model.generate_content(prompt)
        json_response_text = response.text.strip().replace('`', '').replace('json', '')
        print(f"🔍 Resposta da IA: {json_response_text}")
        return json.loads(json_response_text)
    except Exception as e:
        print(f"❌ Erro ao analisar com a IA: {e}")
        return None

def buscar_item_por_nome(nome_item):
    """Busca um item na API de inventário. Retorna uma LISTA de itens encontrados."""
    try:
        response = requests.get(DJANGO_INVENTARIO_URL, params={'search': nome_item})
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"❌ Erro ao buscar item na API Django: {e}")
        return None

def criar_novo_item(nome_item):
    """Cria um novo item no catálogo através da API."""
    print(f"✨ Criando novo item no catálogo: '{nome_item}'...")
    try:
        payload = {'nome': nome_item}
        response = requests.post(DJANGO_INVENTARIO_URL, json=payload)
        response.raise_for_status()
        print("✅ Item criado com sucesso!")
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"❌ Erro ao criar novo item: {e}")
        return None

def buscar_emprestimo_ativo(item_id, responsavel):
    """Busca um empréstimo ativo para um item e responsável específicos."""
    params = {'item': item_id, 'responsavel__icontains': responsavel, 'status': 'ATIVO'}
    try:
        response = requests.get(DJANGO_EMPRESTIMOS_URL, params=params)
        response.raise_for_status()
        data = response.json()
        if data:
            return data[0]
        return None
    except requests.exceptions.RequestException as e:
        print(f"❌ Erro ao buscar empréstimo: {e}")
        return None

def associar_foto_item(file_id, nome_item, token_bot):
    """
    Recebe o ID de um arquivo do Telegram e um nome de item,
    baixa a foto e a envia para a API Django para associá-la ao item.
    """
    try:
        # 1. Encontra o item no nosso inventário
        print(f"🔎 Buscando item '{nome_item}' para associar a foto...")
        itens_encontrados = buscar_item_por_nome(nome_item)
        if not itens_encontrados:
            return f"❓ Não encontrei o item '{nome_item}'. Tente enviar a foto novamente e digite o nome de um item existente."
        if len(itens_encontrados) > 1:
            return "Encontrei múltiplos itens com esse nome. Por favor, seja mais específico."

        item_escolhido = itens_encontrados[0]
        item_id = item_escolhido['id']

        # 2. Obtém o caminho do arquivo via API do Telegram
        print(f"📥 Obtendo informações do arquivo no Telegram...")
        url_file_info = f"https://api.telegram.org/bot{token_bot}/getFile?file_id={file_id}"
        response_info = requests.get(url_file_info)
        response_info.raise_for_status()
        file_path = response_info.json()['result']['file_path']

        # 3. Baixa o arquivo de fato
        url_download = f"https://api.telegram.org/file/bot{token_bot}/{file_path}"
        print(f"⬇️ Baixando a foto de {url_download}...")
        response_download = requests.get(url_download)
        response_download.raise_for_status()

        # 4. Prepara o arquivo para ser enviado para a API Django
        # Usamos um buffer de memória para não precisar salvar o arquivo em disco
        foto_stream = BytesIO(response_download.content)
        foto_stream.name = 'foto.jpg' # A API precisa de um nome para o arquivo

        # 5. Envia o arquivo para a API Django usando PATCH
        url_edicao = f"{DJANGO_INVENTARIO_URL}{item_id}/"
        files_payload = {'foto': foto_stream}

        print(f"📤 Enviando foto para a API Django em {url_edicao}...")
        response_patch = requests.patch(url_edicao, files=files_payload)
        response_patch.raise_for_status()

        return f"✅ Foto associada ao item '{item_escolhido['nome']}' com sucesso!"

    except Exception as e:
        print(f"❌ Erro ao associar foto: {e}")
        return "Ocorreu um erro inesperado ao tentar associar a foto."

def processar_logica(intent, entities, contexto_adicional=None):
    """
    Função principal de lógica, separada da interação com o usuário (sem input).
    Recebe a intenção e pode receber contexto de passos anteriores da conversa.
    Retorna um dicionário indicando o próximo passo.
    """
    try:
        if intent == 'gerar_relatorio':
            data_atual = datetime.datetime.now().strftime("%d-%m-%Y")
            return {
                'status': 'gerar_arquivo',
                'url': f'{DJANGO_INVENTARIO_URL.replace("/api/inventario/", "")}/api/relatorio/estoque/',
                'filename': f'inventario_copa_{data_atual}.xlsx'
            }
        nome_item_alvo = entities.get('nome_item') or entities.get('nome_item_antigo')
        item_escolhido = None

        if contexto_adicional and 'item_escolhido_id' in contexto_adicional:
            response = requests.get(f"{DJANGO_INVENTARIO_URL}{contexto_adicional['item_escolhido_id']}/")
            response.raise_for_status()
            item_escolhido = response.json()
        
        elif nome_item_alvo:
            itens_encontrados = buscar_item_por_nome(nome_item_alvo)
            
            if not itens_encontrados:
                # Se não encontrou, avisa que precisa criar
                return {'status': 'precisa_criar', 'item_nome': nome_item_alvo, 'intent_original': intent, 'entities_original': entities}
            
            elif len(itens_encontrados) == 1:
                item_escolhido = itens_encontrados[0]
            
            else: # Ambiguidade, avisa que precisa escolher
                return {'status': 'precisa_escolher', 'itens': itens_encontrados, 'intent_original': intent, 'entities_original': entities}

        if not item_escolhido:
            return {'status': 'finalizado', 'mensagem': "Não foi possível selecionar um item. Operação cancelada."}

        if intent == 'remover_foto':
            # Para apagar um ImageField, enviamos `null` para ele.
            payload = {'foto': None}
            url_edicao = f"{DJANGO_INVENTARIO_URL}{item_escolhido['id']}/"

            print(f"📞 Enviando PATCH para remover a foto: {url_edicao}")
            response = requests.patch(url_edicao, json=payload)
            response.raise_for_status()

            msg = f"✅ Foto do item '{item_escolhido['nome']}' removida com sucesso."
            return {'status': 'finalizado', 'mensagem': msg}

        elif intent == 'consultar_estoque':
            msg = f"✅ Temos {item_escolhido['quantidade']} unidades de '{item_escolhido['nome']}' em estoque."
            return {'status': 'finalizado', 'mensagem': msg}
        
        elif intent == 'editar_item':
            campo = entities.get('campo_para_editar')
            novo_valor = entities.get('novo_valor')
            if not campo or not novo_valor:
                return {'status': 'finalizado', 'mensagem': "Para editar, preciso saber o campo e o novo valor."}
            campos_editaveis = ['nome', 'sku', 'categoria', 'fornecedor', 'localizacao']
            if campo not in campos_editaveis:
                msg = f"Desculpe, não é possível editar o campo '{campo}'. Campos permitidos: {', '.join(campos_editaveis)}."
                return {'status': 'finalizado', 'mensagem': msg}
            payload = {campo: novo_valor}
            url_edicao = f"{DJANGO_INVENTARIO_URL}{item_escolhido['id']}/"
            response = requests.patch(url_edicao, json=payload)
            response.raise_for_status()
            msg = f"✅ Pronto! O campo '{campo}' do item foi atualizado para '{novo_valor}'."
            return {'status': 'finalizado', 'mensagem': msg}
        
        elif intent == 'registrar_devolucao':
            responsavel = entities.get('responsavel')
            if not responsavel: return {'status': 'finalizado', 'mensagem': "Preciso saber quem está devolvendo o item."}
            emprestimo_ativo = buscar_emprestimo_ativo(item_escolhido['id'], responsavel)
            if not emprestimo_ativo:
                msg = f"❓ Não encontrei um empréstimo ativo de '{item_escolhido['nome']}' para '{responsavel}'."
                return {'status': 'finalizado', 'mensagem': msg}
            
            payload = {}
            quantidade = entities.get('quantidade')
            if quantidade: payload['quantidade'] = quantidade
            
            url_devolucao = f"{DJANGO_EMPRESTIMOS_URL}{emprestimo_ativo['id']}/devolver/"
            response = requests.post(url_devolucao, json=payload)
            response.raise_for_status()
            qtd_devolvida = quantidade if quantidade else emprestimo_ativo.get('quantidade_pendente', emprestimo_ativo.get('quantidade_emprestada'))
            msg = f"✅ Devolução de {qtd_devolvida}x '{item_escolhido['nome']}' por '{responsavel}' registrada com sucesso!"
            return {'status': 'finalizado', 'mensagem': msg}

        elif intent == 'registrar_emprestimo':
            quantidade = entities.get('quantidade', 1)
            responsavel = entities.get('responsavel')
            if not responsavel: return {'status': 'finalizado', 'mensagem': "Para registrar um empréstimo, preciso saber para quem."}
            payload = {'item': item_escolhido['id'], 'quantidade_emprestada': quantidade, 'responsavel': responsavel}
            response = requests.post(DJANGO_EMPRESTIMOS_URL, json=payload)
            response.raise_for_status()
            msg = f"✅ Empréstimo de {quantidade}x '{item_escolhido['nome']}' registrado para '{responsavel}' com sucesso!"
            return {'status': 'finalizado', 'mensagem': msg}
        
        elif intent in ['adicionar_item', 'remover_item']:
            quantidade = entities.get('quantidade')
            if not quantidade: return {'status': 'finalizado', 'mensagem': "Preciso saber a quantidade do item."}
            tipo_movimentacao = 'ENTRADA' if intent == 'adicionar_item' else 'BAIXA'
            payload = {'item': item_escolhido['id'], 'tipo': tipo_movimentacao, 'quantidade': quantidade, 'observacao': f'Movimentação via Chatbot: {item_escolhido["nome"]}'}
            response = requests.post(DJANGO_MOVIMENTACOES_URL, json=payload)
            response.raise_for_status()
            saldo_anterior = item_escolhido['quantidade']
            if tipo_movimentacao == 'ENTRADA': novo_saldo = saldo_anterior + quantidade; acao_verbo = "Adicionadas"
            else: novo_saldo = saldo_anterior - quantidade; acao_verbo = "Removidas"
            msg = f"✅ Pronto! {acao_verbo} {quantidade} unidades de '{item_escolhido['nome']}'. Novo saldo: {novo_saldo}"
            return {'status': 'finalizado', 'mensagem': msg}
        
        else:
            return {'status': 'finalizado', 'mensagem': "Ainda não aprendi a executar essa ação."}

    except requests.exceptions.RequestException as e:
        # Lógica de tratamento de erro que já tínhamos
        error_message = "Houve um problema de comunicação com a API."
        try:
            error_details = e.response.json()
            if error_details:
                primeiro_campo = next(iter(error_details))
                primeira_mensagem = error_details[primeiro_campo][0]
                error_message = f"Erro no sistema: {primeira_mensagem}"
        except: pass
        return {'status': 'finalizado', 'mensagem': error_message}
    except Exception as e:
        return {'status': 'finalizado', 'mensagem': f"Ocorreu um erro inesperado: {e}"}