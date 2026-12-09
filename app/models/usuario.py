"""Modelo de usuário (tabela usuarios)."""

from app.extensions import db
from app.services.comum import agora_utc


# ==========================================
# MODELO DE USUÁRIO
# ==========================================

class Usuario(db.Model):

    __tablename__ = "usuarios"

    id = db.Column(db.Integer, primary_key=True)

    nome = db.Column(
        db.String(100),
        nullable=False
    )

    email = db.Column(
        db.String(254),
        unique=True,
        nullable=False,
        index=True
    )

    senha = db.Column(
        db.String(255),
        nullable=False
    )

    # Perfil escolhido no cadastro (o perfil em uso fica na sessão)
    tipo_perfil = db.Column(
        db.String(20),
        nullable=False
    )

    criado_em = db.Column(
        db.DateTime,
        default=agora_utc,
        nullable=False
    )

    # Etapa 2: Movimentacao tem dois caminhos até usuarios
    # (usuario_id = quem lançou, dono_id = de quem são os dados),
    # então o caminho desta relação precisa ser explícito.
    movimentacoes = db.relationship(
        "Movimentacao",
        backref="usuario",
        foreign_keys="Movimentacao.usuario_id",
        lazy=True,
        cascade="all, delete-orphan"
    )

    categorias = db.relationship(
        "Categoria",
        backref="usuario",
        lazy=True,
        cascade="all, delete-orphan"
    )

    fundos = db.relationship(
        "Fundo",
        backref="usuario",
        lazy=True,
        cascade="all, delete-orphan"
    )

    # Etapa 2: vínculo com uma empresa (None = acesso ainda não
    # liberado pelo proprietário; ver app/services/permissoes.py).
    membro = db.relationship(
        "Membro",
        foreign_keys="Membro.usuario_id",
        back_populates="usuario",
        uselist=False,
        cascade="all, delete-orphan"
    )
