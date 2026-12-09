"""Modelo de categorias (tabela categorias)."""

from app.extensions import db
from app.services.comum import agora_utc


# ==========================================
# MODELO DE CATEGORIAS
# ==========================================

class Categoria(db.Model):

    __tablename__ = "categorias"

    __table_args__ = (
        db.UniqueConstraint(
            "usuario_id", "perfil", "tipo", "nome",
            name="uq_categoria_usuario_perfil_tipo_nome"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)

    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id"),
        nullable=False,
        index=True
    )

    perfil = db.Column(
        db.String(20),
        nullable=False
    )

    tipo = db.Column(
        db.String(10),
        nullable=False
    )

    nome = db.Column(
        db.String(60),
        nullable=False
    )

    criado_em = db.Column(
        db.DateTime,
        default=agora_utc,
        nullable=False
    )
