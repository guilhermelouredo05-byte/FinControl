"""Extensões do Flask (criadas aqui e ligadas ao app em create_app)."""

from flask import request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()

# Histórico das mudanças do banco (pasta migrations/)
migrate = Migrate()

csrf = CSRFProtect()

limiter = Limiter(
    key_func=get_remote_address,
    # Limite geral folgado o bastante para uma interface de verdade;
    # as rotas sensíveis (login e cadastro) têm limites próprios.
    default_limits=["3000 per day", "600 per hour"]
)


@limiter.request_filter
def ignorar_arquivos_estaticos():

    # CSS e JS não contam no limite de requisições
    return request.endpoint == "static"
