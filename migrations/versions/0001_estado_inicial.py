"""estado inicial

Revision ID: 0001
Revises:
Create Date: 2026-11-30

Versão inicial do banco do FinControl: usuarios, categorias,
movimentacoes, fundos e depositos_fundo.

IMPORTANTE: esta versão só cria as tabelas que AINDA NÃO existem. Assim ela
serve para um banco novo (cria tudo) e também para um banco que já existia
antes das migrations (não mexe em nada do que já está lá).
"""
from alembic import op
import sqlalchemy as sa


# identificadores desta versão (usados pelo Alembic)
revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():

    existentes = set(sa.inspect(op.get_bind()).get_table_names())

    if 'usuarios' not in existentes:
        op.create_table('usuarios',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('nome', sa.String(length=100), nullable=False),
            sa.Column('email', sa.String(length=254), nullable=False),
            sa.Column('senha', sa.String(length=255), nullable=False),
            sa.Column('tipo_perfil', sa.String(length=20), nullable=False),
            sa.Column('criado_em', sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_usuarios_email'), 'usuarios', ['email'], unique=True)

    if 'categorias' not in existentes:
        op.create_table('categorias',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('usuario_id', sa.Integer(), nullable=False),
            sa.Column('perfil', sa.String(length=20), nullable=False),
            sa.Column('tipo', sa.String(length=10), nullable=False),
            sa.Column('nome', sa.String(length=60), nullable=False),
            sa.Column('criado_em', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('usuario_id', 'perfil', 'tipo', 'nome', name='uq_categoria_usuario_perfil_tipo_nome')
        )
        op.create_index(op.f('ix_categorias_usuario_id'), 'categorias', ['usuario_id'], unique=False)

    if 'fundos' not in existentes:
        op.create_table('fundos',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('usuario_id', sa.Integer(), nullable=False),
            sa.Column('perfil', sa.String(length=20), nullable=False),
            sa.Column('nome', sa.String(length=60), nullable=False),
            sa.Column('criado_em', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('usuario_id', 'perfil', 'nome', name='uq_fundo_usuario_perfil_nome')
        )
        op.create_index(op.f('ix_fundos_usuario_id'), 'fundos', ['usuario_id'], unique=False)

    if 'movimentacoes' not in existentes:
        op.create_table('movimentacoes',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('usuario_id', sa.Integer(), nullable=False),
            sa.Column('perfil', sa.String(length=20), nullable=False),
            sa.Column('descricao', sa.String(length=120), nullable=False),
            sa.Column('valor_centavos', sa.BigInteger(), nullable=False),
            sa.Column('tipo', sa.String(length=10), nullable=False),
            sa.Column('categoria', sa.String(length=60), nullable=False),
            sa.Column('data', sa.Date(), nullable=False),
            sa.Column('forma_pagamento', sa.String(length=10), nullable=True),
            sa.Column('criado_em', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_movimentacoes_usuario_id'), 'movimentacoes', ['usuario_id'], unique=False)

    if 'depositos_fundo' not in existentes:
        op.create_table('depositos_fundo',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('fundo_id', sa.Integer(), nullable=False),
            sa.Column('valor_centavos', sa.BigInteger(), nullable=False),
            sa.Column('data', sa.Date(), nullable=False),
            sa.Column('criado_em', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['fundo_id'], ['fundos.id'], ),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_depositos_fundo_fundo_id'), 'depositos_fundo', ['fundo_id'], unique=False)


def downgrade():

    # Desfazer a versão inicial apagaria TODAS as tabelas e dados.
    raise RuntimeError(
        "A versão inicial não pode ser desfeita: isso apagaria todos os dados."
    )
