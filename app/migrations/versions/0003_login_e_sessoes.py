"""Login e sessões: cria as tabelas sessions e login_attempts (Etapa 3.3).

Só adiciona tabelas e índices novos; nenhuma tabela existente é alterada.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-21 18:55:59.980227
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Só cria as tabelas sessions e login_attempts: não remove nem altera dados existentes.
destructive: bool | None = False


def upgrade() -> None:
    op.create_table('login_attempts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=64), nullable=False),
    sa.Column('attempted_at', sa.DateTime(), nullable=False),
    sa.Column('succeeded', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_login_attempts_username_attempted_at', 'login_attempts', ['username', 'attempted_at'],
                    unique=False)

    op.create_table('sessions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(), nullable=False),
    sa.Column('revoked_at', sa.DateTime(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_sessions_token_hash'), 'sessions', ['token_hash'], unique=True)
    op.create_index(op.f('ix_sessions_user_id'), 'sessions', ['user_id'], unique=False)


def downgrade() -> None:
    # Desfazer apagaria sessões e o histórico de tentativas. Bloqueado de propósito, como nas
    # revisões anteriores: para voltar a um estado anterior, restaure um backup.
    raise NotImplementedError("Downgrade da 0003 bloqueado: use a restauração de backup.")
