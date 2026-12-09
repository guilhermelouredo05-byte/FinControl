"""etapa 2: membros e permissoes

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09

Etapa 2 (multiusuário): tabelas membros e permissoes_membro, e a
coluna dono_id em movimentacoes (de quem são os dados; usuario_id
passa a ser só "quem lançou").

Bancos antigos ganham, na migração, um vínculo de proprietário
para cada usuário que já existia (dono de si mesmo), e as
movimentações antigas ganham dono_id = usuario_id. Nada é apagado.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():

    existentes = set(sa.inspect(op.get_bind()).get_table_names())

    if 'membros' not in existentes:
        op.create_table('membros',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('usuario_id', sa.Integer(), nullable=False),
            sa.Column('dono_id', sa.Integer(), nullable=False),
            sa.Column('papel', sa.String(length=20), nullable=False),
            sa.Column('criado_em', sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(['dono_id'], ['usuarios.id'], ),
            sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('usuario_id', name='uq_membro_usuario'),
            sa.UniqueConstraint('usuario_id', 'dono_id', name='uq_membro_usuario_dono')
        )
        op.create_index(op.f('ix_membros_dono_id'), 'membros', ['dono_id'], unique=False)
        op.create_index(op.f('ix_membros_usuario_id'), 'membros', ['usuario_id'], unique=False)

    if 'permissoes_membro' not in existentes:
        op.create_table('permissoes_membro',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('membro_id', sa.Integer(), nullable=False),
            sa.Column('chave', sa.String(length=60), nullable=False),
            sa.ForeignKeyConstraint(['membro_id'], ['membros.id'], ),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('membro_id', 'chave', name='uq_permissao_membro_chave')
        )
        op.create_index(op.f('ix_permissoes_membro_membro_id'), 'permissoes_membro', ['membro_id'], unique=False)

    # Coluna dono_id em movimentacoes (com batch, para o SQLite aceitar)
    with op.batch_alter_table('movimentacoes') as lote:
        colunas = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('movimentacoes')}
        if 'dono_id' not in colunas:
            lote.add_column(sa.Column('dono_id', sa.Integer(), nullable=True))
            lote.create_index('ix_movimentacoes_dono_id', ['dono_id'], unique=False)

    conexao = op.get_bind()

    # Cada usuário que já existia vira proprietário de si mesmo
    conexao.execute(text(
        "INSERT INTO membros (usuario_id, dono_id, papel, criado_em) "
        "SELECT id, id, 'proprietario', CURRENT_TIMESTAMP FROM usuarios "
        "WHERE id NOT IN (SELECT usuario_id FROM membros)"
    ))

    # Movimentações antigas: o dono era quem lançou
    conexao.execute(text(
        "UPDATE movimentacoes SET dono_id = usuario_id "
        "WHERE dono_id IS NULL"
    ))


def downgrade():

    with op.batch_alter_table('movimentacoes') as lote:
        lote.drop_index('ix_movimentacoes_dono_id')
        lote.drop_column('dono_id')

    op.drop_table('permissoes_membro')
    op.drop_table('membros')
