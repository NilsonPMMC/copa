import google.generativeai as genai
import os

# --- Coloque sua chave de API aqui ---
GOOGLE_API_KEY = 'AIzaSyC6CCiQSf6phCqLqwppDhSyXEBUusVaTc0'

try:
    print("1. Configurando a API do Google...")
    genai.configure(api_key=GOOGLE_API_KEY, transport='rest')

    print("2. Criando o modelo...")
    model = genai.GenerativeModel('gemini-1.5-flash-latest')

    print("3. Enviando uma requisição de teste...")
    response = model.generate_content("Isso é um teste. Responda apenas com 'OK'.")

    print("4. Resposta recebida da API!")
    print("---------------------------------")
    print(response.text)
    print("---------------------------------")
    print("✅ Teste concluído com sucesso!")

except Exception as e:
    print(f"❌ Ocorreu um erro durante o teste: {e}")