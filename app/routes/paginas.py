"""Páginas HTML e verificação do servidor."""

from flask import Blueprint, current_app, jsonify, redirect, render_template, url_for

from app.services.seguranca import usuario_da_sessao
from app.services.senha import usuario_do_token


bp = Blueprint("paginas", __name__)


# ==========================================
# PÁGINAS (HTML)
# ==========================================

@bp.route("/")
def pagina_inicial():

    if usuario_da_sessao():
        return redirect(url_for("paginas.pagina_painel"))

    return redirect(url_for("paginas.pagina_login"))


@bp.route("/login")
def pagina_login():

    if usuario_da_sessao():
        return redirect(url_for("paginas.pagina_painel"))

    return render_template("login.html")


@bp.route("/cadastro")
def pagina_cadastro():

    if usuario_da_sessao():
        return redirect(url_for("paginas.pagina_painel"))

    return render_template("cadastro.html")


@bp.route("/esqueci-senha")
def pagina_esqueci_senha():

    if usuario_da_sessao():
        return redirect(url_for("paginas.pagina_painel"))

    return render_template(
        "esqueci_senha.html",
        minutos=current_app.config["VALIDADE_LINK_SENHA"] // 60
    )


@bp.route("/redefinir-senha/<token>")
def pagina_redefinir_senha(token):

    # O link já é conferido ao abrir a página; a senha só muda quando
    # o formulário é enviado.
    valido = usuario_do_token(token) is not None

    return render_template(
        "redefinir_senha.html",
        token=token if valido else "",
        token_valido=valido
    )


@bp.route("/painel")
def pagina_painel():

    if not usuario_da_sessao():
        return redirect(url_for("paginas.pagina_login"))

    return render_template("painel.html")


@bp.route("/funcionarios")
def pagina_funcionarios():

    # Etapa 2: painel de funcionários. Quem pode mexer é conferido
    # pela API; aqui só é preciso estar logado.
    if not usuario_da_sessao():
        return redirect(url_for("paginas.pagina_login"))

    return render_template("funcionarios.html")


# ==========================================
# TESTE DO SERVIDOR
# ==========================================

@bp.route("/api/health", methods=["GET"])
def verificar_servidor():

    return jsonify({
        "status": "online",
        "sistema": "FinControl",
        "versao": "2.0"
    })
