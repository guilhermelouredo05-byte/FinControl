"""Sessão, login obrigatório, perfil ativo e cabeçalhos de segurança das respostas."""

from functools import wraps

from flask import request, session

from app.extensions import db
from app.models.usuario import Usuario
from app.services.comum import PERFIS, resposta


def usuario_da_sessao():

    usuario_id = session.get("usuario_id")

    if not usuario_id:
        return None

    usuario = db.session.get(
        Usuario,
        usuario_id
    )

    if usuario is None:
        session.clear()

    return usuario


def usuario_logado(funcao):

    @wraps(funcao)
    def verificar(*args, **kwargs):

        if not session.get("usuario_id"):
            return resposta(
                "Autenticação necessária.",
                401
            )

        usuario = usuario_da_sessao()

        if not usuario:
            return resposta(
                "Sessão inválida.",
                401
            )

        return funcao(usuario, *args, **kwargs)

    return verificar


def perfil_ativo(usuario):

    perfil = session.get("perfil_ativo")

    if perfil not in PERFIS:

        perfil = (
            usuario.tipo_perfil
            if usuario.tipo_perfil in PERFIS
            else "pessoal"
        )

        session["perfil_ativo"] = perfil

    return perfil


def registrar_seguranca(app):

    """Liga os cabeçalhos de segurança em todas as respostas."""

    @app.after_request
    def aplicar_seguranca(response):

        response.headers["X-Content-Type-Options"] = "nosniff"

        response.headers["X-Frame-Options"] = "DENY"

        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' data:; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'; "
            "form-action 'self'"
        )

        if request.path.startswith("/static/"):

            # CSS e JS: o navegador confere se mudou antes de reutilizar
            response.headers["Cache-Control"] = "no-cache"

        else:

            response.headers["Cache-Control"] = "no-store"

        if app.config["ENVIRONMENT"] == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )

        return response
