"""Modelos da Etapa 2: vínculo de uma pessoa com uma empresa (Membro)
e as permissões liberadas para ela (PermissaoMembro).

Uma pessoa tem UM vínculo por vez: ou é proprietária da própria
empresa (dono_id = o próprio id), ou é gerente/funcionária da
empresa de outra pessoa (dono_id = id do proprietário). Quando o
proprietário remove alguém, o vínculo volta a ser "proprietário
de si mesmo", para a pessoa não perder o acesso aos próprios dados.
"""

from app.extensions import db
from app.services.comum import agora_utc


class Membro(db.Model):

    __tablename__ = "membros"

    __table_args__ = (
        db.UniqueConstraint(
            "usuario_id",
            name="uq_membro_usuario"
        ),
        db.UniqueConstraint(
            "usuario_id", "dono_id",
            name="uq_membro_usuario_dono"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)

    usuario_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id"),
        nullable=False,
        index=True
    )

    # De quem são os dados que esta pessoa enxerga
    dono_id = db.Column(
        db.Integer,
        db.ForeignKey("usuarios.id"),
        nullable=False,
        index=True
    )

    papel = db.Column(
        db.String(20),
        nullable=False,
        default="funcionario"
    )

    criado_em = db.Column(
        db.DateTime,
        default=agora_utc,
        nullable=False
    )

    usuario = db.relationship(
        "Usuario",
        foreign_keys=[usuario_id],
        back_populates="membro"
    )

    dono = db.relationship(
        "Usuario",
        foreign_keys=[dono_id]
    )

    permissoes = db.relationship(
        "PermissaoMembro",
        backref="membro",
        lazy="select",
        cascade="all, delete-orphan"
    )

    @property
    def chaves(self):

        return [p.chave for p in self.permissoes]


class PermissaoMembro(db.Model):

    __tablename__ = "permissoes_membro"

    __table_args__ = (
        db.UniqueConstraint(
            "membro_id", "chave",
            name="uq_permissao_membro_chave"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)

    membro_id = db.Column(
        db.Integer,
        db.ForeignKey("membros.id"),
        nullable=False,
        index=True
    )

    chave = db.Column(
        db.String(60),
        nullable=False
    )
