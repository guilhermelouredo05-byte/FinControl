"""Configurações do FinControl.

Tudo o que muda de um computador para outro vem do arquivo .env (veja o
.env.example). Este arquivo lê o .env e entrega os valores para o sistema.
"""

import mimetypes
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"

load_dotenv(BASE_DIR / ".env")

# Garante o tipo correto dos arquivos .js e .css (no Windows o registro
# do sistema às vezes devolve "text/plain" e o navegador bloqueia o script).
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")


def url_do_banco():

    url = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(INSTANCE_DIR / 'fincontrol.db').as_posix()}"
    )

    # Alguns provedores entregam "postgres://", que o SQLAlchemy não aceita
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    return url


def carregar_config():

    """Lê o .env e devolve as configurações do Flask (um dicionário)."""

    chave = os.getenv("SECRET_KEY")

    if not chave:
        raise RuntimeError(
            "SECRET_KEY não configurada. "
            "Configure o arquivo .env antes de iniciar."
        )

    ambiente = os.getenv("FLASK_ENV", "development")

    return {

        "SECRET_KEY": chave,

        "ENVIRONMENT": ambiente,

        "SQLALCHEMY_DATABASE_URI": url_do_banco(),

        "SQLALCHEMY_TRACK_MODIFICATIONS": False,

        # Proteção das sessões
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": ambiente == "production",
        "SESSION_COOKIE_SAMESITE": "Lax",

        "PERMANENT_SESSION_LIFETIME": timedelta(minutes=30),

        # Proteção contra requisições grandes
        "MAX_CONTENT_LENGTH": 16 * 1024,

        # Proteção CSRF
        "WTF_CSRF_ENABLED": True,
        "WTF_CSRF_TIME_LIMIT": 3600,
        "WTF_CSRF_HEADERS": ["X-CSRFToken"],

        "DEBUG": False,

        # Limites de tentativas (configuráveis pelo .env para testar localmente)
        "RATELIMIT_STORAGE_URI": os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
        "LIMITE_CADASTRO": os.getenv("LIMITE_CADASTRO", "5 per hour"),
        "LIMITE_LOGIN": os.getenv("LIMITE_LOGIN", "5 per minute"),
        "LIMITE_ESQUECI_SENHA": os.getenv("LIMITE_ESQUECI_SENHA", "5 per hour"),

        # Endereço do site que vai dentro dos links enviados por e-mail.
        # Em produção, coloque no .env o endereço real (ex.: https://meusite.com.br).
        "BASE_URL": os.getenv("BASE_URL", "http://127.0.0.1:5000").rstrip("/"),

        # Quanto tempo o link de "esqueci minha senha" vale (em segundos)
        "VALIDADE_LINK_SENHA": 30 * 60,

        # Fundos (dinheiro guardado)
        "MAX_FUNDOS_POR_PERFIL": 30,
        "DEPOSITOS_POR_FUNDO_NA_LISTA": 30,

        # Atualiza o banco sozinho ao abrir o sistema (migrations).
        # Para desligar, coloque AUTO_MIGRAR=0 no .env.
        "AUTO_MIGRAR": os.getenv("AUTO_MIGRAR", "1") != "0",

        # Atrás de um proxy (PythonAnywhere, Render, Nginx...) o IP real do
        # visitante vem num cabeçalho. Ative TRUST_PROXY=1 no .env em produção.
        "TRUST_PROXY": os.getenv("TRUST_PROXY") == "1",
    }
