"""FinControl: fábrica do aplicativo Flask.

create_app() monta o sistema: lê a configuração, liga as extensões,
registra as rotas e prepara o banco de dados.
"""

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, limiter, migrate
from config import BASE_DIR, INSTANCE_DIR, carregar_config


def create_app(configuracao=None):

    """Monta e devolve o aplicativo.

    `configuracao` (opcional) troca valores lidos do .env; é usado
    pelos testes.
    """

    INSTANCE_DIR.mkdir(exist_ok=True)

    config = carregar_config()

    if configuracao:
        config.update(configuracao)

    app = Flask(
        __name__,
        instance_path=str(INSTANCE_DIR),
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static")
    )

    app.config.update(config)

    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=1,
            x_proto=1,
            x_host=1
        )

    db.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # render_as_batch: permite alterar tabelas também no SQLite
    migrate.init_app(
        app,
        db,
        directory=str(BASE_DIR / "migrations"),
        render_as_batch=True
    )

    # Importar os modelos registra as tabelas no SQLAlchemy
    from app.models import categoria, fundo, membro, movimentacao, usuario  # noqa: F401
    from app.routes import (
        autenticacao, categorias, dashboard, funcionarios, fundos,
        movimentacoes, paginas, relatorios
    )
    from app.routes.erros import registrar_erros
    from app.services.banco import preparar_banco
    from app.services.seguranca import registrar_seguranca

    registrar_seguranca(app)

    # Cada arquivo da pasta routes/ é um "blueprint" (um grupo de rotas)
    for modulo in (
        paginas, autenticacao, categorias, movimentacoes,
        dashboard, relatorios, fundos, funcionarios
    ):
        app.register_blueprint(modulo.bp)

    registrar_erros(app)

    with app.app_context():
        preparar_banco()

    return app
