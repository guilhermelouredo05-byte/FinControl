"""Modelos de fundos (dinheiro guardado): fundos e depositos_fundo."""

from app.extensions import db
from app.services.comum import agora_utc


# ==========================================
# MODELOS DE FUNDOS (DINHEIRO GUARDADO)
# ==========================================

class Fundo(db.Model):

    __tablename__ = "fundos"

    __table_args__ = (
        db.UniqueConstraint(
            "usuario_id", "perfil", "nome",
            name="uq_fundo_usuario_perfil_nome"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)

    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id"),
        nullable=False,
        index=True
    )

    # Cada perfil (pessoal ou empresarial) tem os seus próprios fundos
    perfil = db.Column(
        db.String(20),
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

    depositos = db.relationship(
        "DepositoFundo",
        backref="fundo",
        lazy=True,
        cascade="all, delete-orphan"
    )


class DepositoFundo(db.Model):

    """Cada vez que a pessoa guarda um valor em um fundo."""

    __tablename__ = "depositos_fundo"

    id = db.Column(db.Integer, primary_key=True)

    fundo_id = db.Column(
        db.Integer,
        db.ForeignKey("fundos.id"),
        nullable=False,
        index=True
    )

    valor_centavos = db.Column(
        db.BigInteger,
        nullable=False
    )

    data = db.Column(
        db.Date,
        nullable=False
    )

    criado_em = db.Column(
        db.DateTime,
        default=agora_utc,
        nullable=False
    )
