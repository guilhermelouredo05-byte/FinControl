"""Modelo de movimentações financeiras (tabela movimentacoes)."""

from app.extensions import db
from app.services.comum import agora_utc


# ==========================================
# MODELO DE MOVIMENTAÇÕES FINANCEIRAS
# ==========================================

class Movimentacao(db.Model):

    __tablename__ = "movimentacoes"

    id = db.Column(db.Integer, primary_key=True)

    # Quem lançou a movimentação (o autor). Na Etapa 1 era também o
    # dono dos dados; na Etapa 2 o dono é dono_id (abaixo).
    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id"),
        nullable=False,
        index=True
    )

    # Etapa 2: de quem são os dados (o proprietário da empresa).
    # None nas movimentações antigas: vale usuario_id (o autor era o dono).
    dono_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id"),
        nullable=True,
        index=True
    )

    # "pessoal" ou "empresarial": cada perfil tem o seu próprio caixa
    perfil = db.Column(
        db.String(20),
        nullable=False,
        default="pessoal"
    )

    descricao = db.Column(
        db.String(120),
        nullable=False
    )

    valor_centavos = db.Column(
        db.BigInteger,
        nullable=False
    )

    tipo = db.Column(
        db.String(10),
        nullable=False
    )

    categoria = db.Column(
        db.String(60),
        nullable=False
    )

    data = db.Column(
        db.Date,
        nullable=False
    )

    # "pix", "cartao" ou "dinheiro". Fica vazio (None) nas movimentações
    # criadas antes deste campo existir: aparecem como "Não informado".
    forma_pagamento = db.Column(
        db.String(10),
        nullable=True
    )

    criado_em = db.Column(
        db.DateTime,
        default=agora_utc,
        nullable=False
    )
