"""Links assinados de "esqueci minha senha" (sem guardar nada no banco)."""

import hashlib
import hmac

from flask import current_app
from itsdangerous import BadData, URLSafeTimedSerializer

from app.extensions import db
from app.models.usuario import Usuario


# ==========================================
# RECUPERAR SENHA: FUNÇÕES AUXILIARES
# ==========================================

def serializador_de_senha():

    # Cria e confere links assinados com a SECRET_KEY.
    # Nada é guardado no banco: o próprio link carrega a data de criação.
    return URLSafeTimedSerializer(
        current_app.config["SECRET_KEY"],
        salt="fincontrol-redefinir-senha"
    )


def marca_da_senha(usuario):

    """Resumo da senha atual. Quando a senha muda, os links antigos
    deixam de valer (cada link só funciona uma vez)."""

    return hashlib.sha256(
        usuario.senha.encode("utf-8")
    ).hexdigest()[:20]


def criar_token_de_senha(usuario):

    return serializador_de_senha().dumps({
        "id": usuario.id,
        "marca": marca_da_senha(usuario)
    })


def usuario_do_token(token):

    """Devolve o dono do link ou None (link inválido, vencido ou já usado)."""

    try:
        dados = serializador_de_senha().loads(
            token,
            max_age=current_app.config["VALIDADE_LINK_SENHA"]
        )

    except BadData:
        return None

    if not isinstance(dados, dict):
        return None

    usuario_id = dados.get("id")

    if not isinstance(usuario_id, int):
        return None

    usuario = db.session.get(Usuario, usuario_id)

    if usuario is None:
        return None

    if not hmac.compare_digest(
        str(dados.get("marca", "")),
        marca_da_senha(usuario)
    ):
        return None

    return usuario


def texto_do_email_de_senha(usuario, link):

    primeiro_nome = usuario.nome.split()[0]

    minutos = current_app.config["VALIDADE_LINK_SENHA"] // 60

    return (
        f"Olá, {primeiro_nome}!\n\n"
        "Recebemos um pedido para redefinir a senha da sua conta "
        "no FinControl.\n\n"
        "Para escolher uma nova senha, abra o link abaixo "
        f"(vale por {minutos} minutos e só pode ser usado uma vez):\n\n"
        f"{link}\n\n"
        "Se você não fez esse pedido, ignore este e-mail: "
        "a sua senha continua a mesma.\n"
    )
