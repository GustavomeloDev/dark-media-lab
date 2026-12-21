"""Contas de usuário: cria a tabela users (Etapa 3.2).

Só adiciona uma tabela nova; nenhuma tabela existente é alterada.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21 15:51:08.128889
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Só cria a tabela users: não remove nem altera dados existentes.
destructive: bool | None = False


def upgrade() -> None:
    op.create_table('users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('username', sa.String(length=32), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(), nullable=False),
    sa.Column('updated_at', sa.DateTime(), nullable=False),
    sa.Column('last_login_at', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('username')
    )


def downgrade() -> None:
    # Desfazer apagaria as contas. Bloqueado de propósito, como na linha de base:
    # para voltar a um estado anterior, restaure um backup (python -m app.dbtools restaurar).
    raise NotImplementedError("Downgrade da 0002 bloqueado: use a restauração de backup.")
