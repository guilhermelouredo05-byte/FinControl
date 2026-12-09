"""Tratamento de erros (JSON) de todo o sistema."""

from flask_wtf.csrf import CSRFError

from app.extensions import db
from app.services.comum import ErroValidacao, resposta


def registrar_erros(app):

    """Respostas de erro em JSON para o front-end."""

    @app.errorhandler(ErroValidacao)
    def erro_validacao(error):

        return resposta(error.mensagem, error.status)

    @app.errorhandler(CSRFError)
    def erro_csrf(error):

        return resposta(
            "Requisição bloqueada por segurança CSRF.",
            400
        )

    @app.errorhandler(429)
    def limite_excedido(error):

        return resposta(
            "Muitas requisições. Aguarde antes de tentar novamente.",
            429
        )

    @app.errorhandler(404)
    def pagina_nao_encontrada(error):

        return resposta(
            "Rota não encontrada.",
            404
        )

    @app.errorhandler(405)
    def metodo_nao_permitido(error):

        return resposta(
            "Método não permitido.",
            405
        )

    @app.errorhandler(413)
    def arquivo_muito_grande(error):

        return resposta(
            "Requisição muito grande.",
            413
        )

    @app.errorhandler(500)
    def erro_interno(error):

        db.session.rollback()

        app.logger.error(
            "Erro interno no servidor.",
            exc_info=True
        )

        return resposta(
            "Erro interno. Tente novamente mais tarde.",
            500
        )
