# telegram_bot.py (versão final com botões interativos)

import asyncio
import requests
from io import BytesIO
from functools import wraps
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (Application, CommandHandler, MessageHandler, filters,
                          ContextTypes, ConversationHandler, CallbackQueryHandler)

import chatbot_orchestrator as orquestrador
import os

# --- CONFIGURAÇÃO ---
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
AUTHORIZED_USER_IDS = [8314079126, 7963066890, 7587992384]
ESCOLHENDO_ITEM, CONFIRMANDO_CRIACAO, ASSOCIANDO_FOTO = range(3)

def restricted(func):
    """
    Um decorator que restringe o uso de um handler a usuários autorizados.
    """
    @wraps(func)
    async def wrapped(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        user_id = update.effective_user.id
        if user_id not in AUTHORIZED_USER_IDS:
            print(f"🚫 Acesso negado para o usuário não autorizado: {user_id}")
            await update.message.reply_text("Desculpe, você não tem permissão para usar este assistente.")
            return # Interrompe a execução
        return await func(update, context, *args, **kwargs)
    return wrapped

@restricted
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handler para o comando /start."""
    await update.message.reply_text('Olá! Sou seu assistente de inventário. Envie um comando ou uma foto para começar.')

@restricted
async def get_my_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Envia de volta o ID do Telegram do usuário."""
    user_id = update.effective_user.id
    await update.message.reply_text(f"O seu ID de usuário do Telegram é: `{user_id}`", parse_mode='MarkdownV2')

@restricted
async def handle_text_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Ponto de entrada para comandos de texto."""
    texto_usuario = update.message.text
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action='typing')
    
    analise = await asyncio.to_thread(orquestrador.analisar_comando_com_ia, texto_usuario)
    if not analise:
        await update.message.reply_text("Desculpe, não consegui processar sua solicitação com a IA.")
        return ConversationHandler.END

    resultado_logica = await asyncio.to_thread(orquestrador.processar_logica, analise['intent'], analise['entities'])
    context.user_data['conversa'] = resultado_logica

    if resultado_logica['status'] == 'finalizado':
        await update.message.reply_text(resultado_logica['mensagem'])
        return ConversationHandler.END
    
    elif resultado_logica['status'] == 'gerar_arquivo':
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action='upload_document')
        await update.message.reply_text("Gerando seu relatório... por favor, aguarde.")
        
        try:
            response = requests.get(resultado_logica['url'])
            response.raise_for_status()
            
            # Usa BytesIO para tratar o conteúdo do arquivo em memória
            arquivo_excel = BytesIO(response.content)
            arquivo_excel.name = resultado_logica['filename']
            
            await context.bot.send_document(
                chat_id=update.effective_chat.id,
                document=arquivo_excel,
                filename=resultado_logica['filename']
            )
        except requests.exceptions.RequestException as e:
            print(f"❌ Erro ao baixar o relatório: {e}")
            await update.message.reply_text("Desculpe, não consegui baixar o relatório do sistema.")
            
        return ConversationHandler.END

    elif resultado_logica['status'] == 'precisa_criar':
        keyboard = [
            [
                InlineKeyboardButton("👍 Sim, cadastrar", callback_data=f"criar_sim"),
                InlineKeyboardButton("👎 Não", callback_data="criar_nao"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        msg = f"❓ Não encontrei o item '{resultado_logica['item_nome']}'. Deseja cadastrá-lo?"
        await update.message.reply_text(msg, reply_markup=reply_markup)
        return CONFIRMANDO_CRIACAO

    elif resultado_logica['status'] == 'precisa_escolher':
        keyboard = [
            [InlineKeyboardButton(item['nome'], callback_data=f"escolher_{item['id']}")]
            for item in resultado_logica['itens']
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        msg = "Encontrei mais de um item com esse nome. A qual você se refere?"
        await update.message.reply_text(msg, reply_markup=reply_markup)
        return ESCOLHENDO_ITEM

    return ConversationHandler.END

@restricted
async def handle_photo_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Ponto de entrada para quando uma foto é recebida."""
    photo_file = update.message.photo[-1]
    context.user_data['photo_file_id'] = photo_file.file_id
    await update.message.reply_text("Ótima foto! Para qual item do inventário ela serve? Digite o nome do item ou /cancelar.")
    return ASSOCIANDO_FOTO

# --- Handlers de Callback (para cliques em botões) ---

async def handle_escolha_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Processa o clique no botão de escolha de item."""
    query = update.callback_query
    await query.answer() # Importante para dar feedback ao usuário que o clique foi recebido
    
    item_id_escolhido = int(query.data.split('_')[1])
    dados_conversa = context.user_data.get('conversa')
    
    # Encontra o nome do item para dar um feedback claro
    nome_item_escolhido = next((item['nome'] for item in dados_conversa['itens'] if item['id'] == item_id_escolhido), "item desconhecido")
    await query.edit_message_text(text=f"Ok, prosseguindo com '{nome_item_escolhido}'. Processando...")

    contexto = {'item_escolhido_id': item_id_escolhido}
    resultado_final = await asyncio.to_thread(
        orquestrador.processar_logica,
        dados_conversa['intent_original'],
        dados_conversa['entities_original'],
        contexto
    )
    await query.edit_message_text(text=resultado_final['mensagem'])
    context.user_data.clear()
    return ConversationHandler.END

async def handle_criacao_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Processa o clique nos botões Sim/Não para criar um item."""
    query = update.callback_query
    await query.answer()

    dados_conversa = context.user_data.get('conversa')
    
    if query.data == "criar_sim":
        await query.edit_message_text(text=f"Ok, cadastrando '{dados_conversa['item_nome']}' e continuando a operação...")
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action='typing')
        
        novo_item = await asyncio.to_thread(orquestrador.criar_novo_item, dados_conversa['item_nome'])
        if novo_item:
            contexto = {'item_escolhido_id': novo_item['id']}
            resultado_final = await asyncio.to_thread(
                orquestrador.processar_logica,
                dados_conversa['intent_original'],
                dados_conversa['entities_original'],
                contexto
            )
            await query.edit_message_text(text=resultado_final['mensagem'])
        else:
            await query.edit_message_text(text="Ocorreu um erro ao criar o item.")
    else: # criar_nao
        await query.edit_message_text(text="Ok, operação cancelada.")
    
    context.user_data.clear()
    return ConversationHandler.END

# --- Handlers de Texto (para estados da conversa) ---

async def handle_photo_association(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Processa o nome do item que o usuário digitou após enviar a foto."""
    nome_item = update.message.text
    photo_file_id = context.user_data.get('photo_file_id')

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action='upload_photo')
    resultado = await asyncio.to_thread(orquestrador.associar_foto_item, photo_file_id, nome_item, TELEGRAM_TOKEN)

    await update.message.reply_text(resultado)
    context.user_data.clear()
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Cancela a conversa atual."""
    # Verifica se há uma query (clique de botão) para editar a mensagem original
    if update.callback_query:
        await update.callback_query.edit_message_text("Operação cancelada.")
    else:
        await update.message.reply_text("Operação cancelada.")
    context.user_data.clear()
    return ConversationHandler.END

def main() -> None:
    """Inicia o bot e configura o ConversationHandler."""
    print("🚀 Iniciando o bot do Telegram (v1.2 com Botões)...")
    application = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .connect_timeout(30)
        .read_timeout(30)
        .build()
    )

    conv_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_entry),
            MessageHandler(filters.PHOTO, handle_photo_entry)
        ],
        states={
            ESCOLHENDO_ITEM: [CallbackQueryHandler(handle_escolha_button)],
            CONFIRMANDO_CRIACAO: [CallbackQueryHandler(handle_criacao_button)],
            ASSOCIANDO_FOTO: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_photo_association)],
        },
        fallbacks=[CommandHandler("cancelar", cancel)],
    )
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("get_my_id", get_my_id))
    application.add_handler(conv_handler)
    
    print("✅ Bot iniciado. Escutando por mensagens...")
    application.run_polling(drop_pending_updates=True)

if __name__ == '__main__':
    main()