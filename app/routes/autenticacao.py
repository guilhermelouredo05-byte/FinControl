"""Cadastro, login, logout, perfil ativo e recuperação de senha ("esqueci minha senha")."""

from flask import Blueprint, current_app, jsonify, request, session, url_for
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import generate_csrf
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, limiter
from app.models.usuario import Usuario
from app.services.comum import limpar_texto, obter_json, PERFIS, resposta, validar_email
from app.services.emails import disparar_email, email_em_modo_teste
from app.services.financeiro import criar_categorias_padrao, garantir_categorias_padrao
from app.services.permissoes import contexto_do_usuario, criar_membro
from app.services.seguranca import perfil_ativo, usuario_logado
from app.services.senha import criar_token_de_senha, texto_do_email_de_senha, usuario_do_token


bp = Blueprint("autenticacao", __name__)


# ==========================================
# TOKEN CSRF
# ==========================================

@bp.route("/api/csrf-token", methods=["GET"])
def obter_token():

    return jsonify({
        "csrf_token": generate_csrf()
    })


# ==========================================
# CADASTRO DE USUÁRIO
# ==========================================

@bp.route("/api/cadastro", methods=["POST"])
@limiter.limit(lambda: current_app.config["LIMITE_CADASTRO"])
def cadastrar_usuario():

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    nome = dados.get("nome")
    email = dados.get("email")
    senha = dados.get("senha")
    perfil = dados.get("perfil")

    if not all(
        isinstance(v, str)
        for v in (nome, email, senha, perfil)
    ):
        return resposta("Preencha todos os campos corretamente.", 400)

    nome = limpar_texto(nome)
    email = email.strip().lower()

    if nome is None or not 2 <= len(nome) <= 100:
        return resposta("Nome inválido.", 400)

    if not validar_email(email):
        return resposta("E-mail inválido.", 400)

    if len(senha) < 12 or len(senha) > 128:
        return resposta(
            "A senha deve ter entre 12 e 128 caracteres.",
            400
        )

    if perfil not in PERFIS:
        return resposta("Perfil inválido.", 400)

    novo_usuario = Usuario(
        nome=nome,
        email=email,
        senha=generate_password_hash(
            senha,
            method="scrypt"
        ),
        tipo_perfil=perfil
    )

    try:

        db.session.add(novo_usuario)

        db.session.commit()

    except IntegrityError:

        db.session.rollback()

        return resposta(
            "Não foi possível criar a conta com esses dados.",
            409
        )

    criar_categorias_padrao(novo_usuario.id, perfil)

    # Etapa 2: quem se cadastra é proprietário da própria empresa
    # (dono de si mesmo). Sem isso, o acesso ficaria "aguardando".
    criar_membro(novo_usuario.id, novo_usuario.id, "proprietario")

    db.session.commit()

    session.clear()

    session["usuario_id"] = novo_usuario.id

    session["perfil_ativo"] = perfil

    session.permanent = True

    return resposta(
        "Conta criada com sucesso.",
        201,
        usuario={
            "id": novo_usuario.id,
            "nome": novo_usuario.nome,
            "perfil": novo_usuario.tipo_perfil
        },
        csrf_token=generate_csrf()
    )


# ==========================================
# LOGIN
# ==========================================

# Senha fictícia: usada para gastar o mesmo tempo quando o e-mail não
# existe, impedindo que alguém descubra e-mails cadastrados pelo tempo
# de resposta.
HASH_FALSO = generate_password_hash(
    "senha-ficticia-para-igualar-o-tempo",
    method="scrypt"
)


def chave_login_por_email():

    dados = request.get_json(silent=True)

    email = dados.get("email") if isinstance(dados, dict) else None

    if isinstance(email, str):
        return "login-email:" + email.strip().lower()[:254]

    return get_remote_address()


@bp.route("/api/login", methods=["POST"])
@limiter.limit(lambda: current_app.config["LIMITE_LOGIN"])
@limiter.limit("10 per hour", key_func=chave_login_por_email)
def login():

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    email = dados.get("email")
    senha = dados.get("senha")

    if not isinstance(email, str) or not isinstance(senha, str):
        return resposta("E-mail ou senha inválidos.", 401)

    if len(email) > 254 or len(senha) > 128:
        return resposta("E-mail ou senha inválidos.", 401)

    usuario = Usuario.query.filter_by(
        email=email.strip().lower()
    ).first()

    senha_confere = check_password_hash(
        usuario.senha if usuario else HASH_FALSO,
        senha
    )

    if not usuario or not senha_confere:

        current_app.logger.info(
            "Tentativa de login recusada (IP %s).",
            get_remote_address()
        )

        return resposta(
            "E-mail ou senha inválidos.",
            401
        )

    session.clear()

    session["usuario_id"] = usuario.id

    session["perfil_ativo"] = usuario.tipo_perfil

    session.permanent = True

    return resposta(
        "Login realizado.",
        200,
        usuario={
            "id": usuario.id,
            "nome": usuario.nome,
            "perfil": usuario.tipo_perfil
        },
        csrf_token=generate_csrf()
    )


# ==========================================
# RECUPERAR SENHA ("ESQUECI MINHA SENHA")
# ==========================================

def chave_esqueci_por_email():

    dados = request.get_json(silent=True)

    email = dados.get("email") if isinstance(dados, dict) else None

    if isinstance(email, str):
        return "esqueci-email:" + email.strip().lower()[:254]

    return get_remote_address()


@bp.route("/api/esqueci-senha", methods=["POST"])
@limiter.limit(lambda: current_app.config["LIMITE_ESQUECI_SENHA"])
@limiter.limit("3 per hour", key_func=chave_esqueci_por_email)
def esqueci_senha():

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    email = dados.get("email")

    if not isinstance(email, str):
        return resposta("Informe um e-mail válido.", 400)

    email = email.strip().lower()

    if not validar_email(email):
        return resposta("Informe um e-mail válido.", 400)

    usuario = Usuario.query.filter_by(email=email).first()

    if usuario:

        token = criar_token_de_senha(usuario)

        link = current_app.config["BASE_URL"] + url_for(
            "paginas.pagina_redefinir_senha",
            token=token
        )

        disparar_email(
            usuario.email,
            "FinControl: redefinir sua senha",
            texto_do_email_de_senha(usuario, link)
        )

    elif email_em_modo_teste():

        # Só aparece no terminal de quem está desenvolvendo
        print(
            f"\n[modo de teste] Nenhuma conta com o e-mail {email}: "
            "nenhum link foi gerado.\n",
            flush=True
        )

    # A resposta é sempre a mesma, exista a conta ou não: assim ninguém
    # descobre quais e-mails estão cadastrados.
    return resposta(
        "Se esse e-mail estiver cadastrado, enviamos um link para criar "
        f"uma nova senha. Ele vale por {current_app.config['VALIDADE_LINK_SENHA'] // 60} minutos.",
        200,
        modo_teste=email_em_modo_teste()
    )


@bp.route("/api/redefinir-senha", methods=["POST"])
@limiter.limit("10 per hour")
def redefinir_senha():

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    token = dados.get("token")
    senha = dados.get("senha")

    if not isinstance(token, str) or not isinstance(senha, str):
        return resposta("Dados inválidos.", 400)

    usuario = usuario_do_token(token)

    if usuario is None:
        return resposta(
            "Este link expirou ou já foi usado. Peça um novo.",
            400
        )

    if len(senha) < 12 or len(senha) > 128:
        return resposta(
            "A senha deve ter entre 12 e 128 caracteres.",
            400
        )

    usuario.senha = generate_password_hash(
        senha,
        method="scrypt"
    )

    db.session.commit()

    # Quem estava logado precisa entrar de novo com a senha nova
    session.clear()

    return resposta(
        "Senha alterada com sucesso. Entre com a nova senha.",
        200,
        csrf_token=generate_csrf()
    )


# ==========================================
# LOGOUT
# ==========================================

@bp.route("/api/logout", methods=["POST"])
@usuario_logado
def logout(usuario):

    session.clear()

    return resposta("Sessão encerrada.")


# ==========================================
# INFORMAÇÕES DO USUÁRIO
# ==========================================

@bp.route("/api/me", methods=["GET"])
@usuario_logado
def meu_usuario(usuario):

    ctx = contexto_do_usuario(usuario)

    # Etapa 2: papel e permissões na empresa; aguardando=True quando
    # a pessoa ainda não foi adicionada pelo proprietário.
    return jsonify({

        "id": usuario.id,

        "nome": usuario.nome,

        "email": usuario.email,

        # Perfil que está em uso agora (pessoal ou empresarial)
        "perfil": ctx.perfil if ctx else perfil_ativo(usuario),

        # Perfil escolhido no cadastro
        "perfil_cadastro": usuario.tipo_perfil,

        "papel": ctx.papel if ctx else None,

        "permissoes": sorted(ctx.permissoes) if ctx else [],

        "dono_id": ctx.dono_id if ctx else None,

        "aguardando": ctx is None

    })


# ==========================================
# TROCAR DE PERFIL (PESSOAL / EMPRESARIAL)
# ==========================================

@bp.route("/api/perfil", methods=["PUT"])
@usuario_logado
def trocar_perfil(usuario):

    dados = obter_json()

    if dados is None:
        return resposta("Dados inválidos.", 400)

    perfil = dados.get("perfil")

    if perfil not in PERFIS:
        return resposta("Perfil inválido.", 400)

    # Etapa 2: gerente e funcionário trabalham sempre no caixa da
    # empresa e não têm perfil pessoal. Só o proprietário troca.
    ctx = contexto_do_usuario(usuario)

    if ctx is not None and not ctx.eh_proprietario:
        return resposta(
            "Só o proprietário pode trocar de perfil.",
            403
        )

    session["perfil_ativo"] = perfil

    garantir_categorias_padrao(usuario.id, perfil)

    return resposta(
        "Perfil alterado.",
        perfil=perfil
    )
