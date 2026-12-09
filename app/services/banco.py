"""Preparação do banco ao abrir o sistema (migrations) e atualização
de bancos criados por versões antigas."""

from flask import current_app
from flask_migrate import upgrade
from sqlalchemy import inspect, text

from app.extensions import db
from app.models.categoria import Categoria


# ==========================================
# INICIALIZAÇÃO E ATUALIZAÇÃO DO BANCO
# ==========================================

def migrar_banco():

    """Atualiza bancos criados por versões antigas, sem apagar dados."""

    inspetor = inspect(db.engine)

    if "movimentacoes" not in inspetor.get_table_names():
        return

    colunas = {
        c["name"]
        for c in inspetor.get_columns("movimentacoes")
    }

    if "perfil" in colunas:
        return

    # Versão antiga: as movimentações passam a pertencer ao perfil
    # que o usuário escolheu no cadastro.
    db.session.execute(text(
        "ALTER TABLE movimentacoes "
        "ADD COLUMN perfil VARCHAR(20) NOT NULL DEFAULT 'pessoal'"
    ))

    db.session.execute(text(
        "UPDATE movimentacoes SET perfil = ("
        "SELECT tipo_perfil FROM usuarios "
        "WHERE usuarios.id = movimentacoes.usuario_id)"
    ))

    # As categorias que já estavam em uso viram categorias cadastradas
    usadas = db.session.execute(text(
        "SELECT DISTINCT usuario_id, perfil, tipo, categoria "
        "FROM movimentacoes"
    )).all()

    for usuario_id, perfil, tipo, nome in usadas:

        db.session.add(Categoria(
            usuario_id=usuario_id,
            perfil=perfil,
            tipo=tipo,
            nome=nome
        ))

    db.session.commit()


def migrar_forma_pagamento():

    """Adiciona a coluna forma_pagamento em bancos criados antes dela existir.

    Bancos novos já nascem com a coluna (db.create_all). Nos antigos as
    movimentações continuam como estão e ficam com "Não informado".
    """

    inspetor = inspect(db.engine)

    if "movimentacoes" not in inspetor.get_table_names():
        return

    colunas = {
        c["name"]
        for c in inspetor.get_columns("movimentacoes")
    }

    if "forma_pagamento" in colunas:
        return

    db.session.execute(text(
        "ALTER TABLE movimentacoes "
        "ADD COLUMN forma_pagamento VARCHAR(10)"
    ))

    db.session.commit()


def preparar_banco():

    """Atualiza o banco toda vez que o sistema abre. Nada é apagado.

    - Banco novo: as migrations criam todas as tabelas.
    - Banco criado antes das migrations (como o seu): primeiro as colunas
      antigas são ajustadas; depois as migrations criam só o que falta.
    - Banco já controlado pelas migrations: aplica só as que faltam.

    Para desligar, coloque AUTO_MIGRAR=0 no .env.
    """

    if not current_app.config["AUTO_MIGRAR"]:
        return

    tabelas = set(inspect(db.engine).get_table_names())

    if "alembic_version" not in tabelas and "usuarios" in tabelas:

        migrar_banco()

        migrar_forma_pagamento()

    upgrade()
