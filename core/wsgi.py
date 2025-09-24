import os
from pathlib import Path
from dotenv import load_dotenv

from django.core.wsgi import get_wsgi_application

# Constrói o caminho para a raiz do projeto (um nível acima de 'core')
BASE_DIR = Path(__file__).resolve().parent.parent

# Aponta EXATAMENTE para o seu arquivo .env e o carrega
load_dotenv(os.path.join(BASE_DIR, '.env'))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

application = get_wsgi_application()