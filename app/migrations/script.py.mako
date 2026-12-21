"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Create Date: ${create_date}
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
${imports if imports else ""}

revision: str = ${repr(up_revision)}
down_revision: str | None = ${repr(down_revision)}
branch_labels: str | Sequence[str] | None = ${repr(branch_labels)}
depends_on: str | Sequence[str] | None = ${repr(depends_on)}

# OBRIGATÓRIO: classifique esta migração antes de aplicá-la.
#   False -> só adiciona (tabela, coluna anulável/com padrão, índice). Pode rodar com `migrar`.
#   True  -> remove ou altera dados/colunas/tabelas. Só roda com `migrar --permitir-destrutiva`.
# Enquanto for None, `python -m app.dbtools migrar` se recusa a aplicá-la.
destructive: bool | None = None


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
