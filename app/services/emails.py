"""Envio de e-mails (modo de teste no terminal ou SMTP de verdade)."""

import os
import smtplib
import ssl
import threading
from email.message import EmailMessage

from flask import current_app


def email_em_modo_teste():

    """True enquanto o envio real não está configurado (sem MAIL_SERVER)."""

    return current_app.config["ENVIRONMENT"] != "production" and not os.getenv("MAIL_SERVER")


def enviar_email(destino, assunto, texto):

    """Envia um e-mail de texto simples. Nunca levanta erro: só registra no log."""

    servidor = os.getenv("MAIL_SERVER")

    if not servidor:

        if current_app.config["ENVIRONMENT"] == "production":

            current_app.logger.error(
                "MAIL_SERVER não configurado: e-mail não enviado."
            )

            return False

        # Modo de teste: mostra o e-mail no terminal em vez de enviar
        linha = "=" * 62

        print(
            f"\n{linha}\n"
            "E-MAIL (modo de teste: nada foi enviado de verdade)\n"
            f"Para: {destino}\n"
            f"Assunto: {assunto}\n"
            f"{'-' * 62}\n"
            f"{texto}"
            f"{linha}\n",
            flush=True
        )

        return True

    try:

        porta = int(os.getenv("MAIL_PORT", "587"))
        usuario_smtp = os.getenv("MAIL_USERNAME")
        senha_smtp = os.getenv("MAIL_PASSWORD")

        remetente = (
            os.getenv("MAIL_FROM")
            or usuario_smtp
            or "nao-responda@fincontrol.local"
        )

        mensagem = EmailMessage()

        mensagem["Subject"] = assunto
        mensagem["From"] = remetente
        mensagem["To"] = destino

        mensagem.set_content(texto)

        contexto = ssl.create_default_context()

        usar_ssl = os.getenv("MAIL_USE_SSL") == "1"

        if usar_ssl:

            conexao = smtplib.SMTP_SSL(
                servidor,
                porta,
                timeout=20,
                context=contexto
            )

        else:

            conexao = smtplib.SMTP(
                servidor,
                porta,
                timeout=20
            )

        with conexao:

            if not usar_ssl and os.getenv("MAIL_USE_TLS", "1") != "0":
                conexao.starttls(context=contexto)

            if usuario_smtp and senha_smtp:
                conexao.login(usuario_smtp, senha_smtp)

            conexao.send_message(mensagem)

        return True

    except Exception:

        current_app.logger.error(
            "Falha ao enviar e-mail.",
            exc_info=True
        )

        return False


def disparar_email(destino, assunto, texto):

    """Envia sem a pessoa esperar (e sem revelar, pelo tempo de resposta,
    se o e-mail existe no sistema)."""

    if not os.getenv("MAIL_SERVER"):

        # Sem servidor de e-mail, só imprime no terminal: é instantâneo
        enviar_email(destino, assunto, texto)

        return

    threading.Thread(
        target=enviar_email,
        args=(destino, assunto, texto),
        daemon=True
    ).start()
