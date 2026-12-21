"""Ambiente do Alembic.

Fonte da URL, em ordem: conexão passada pelo código (config.attributes["connection"]),
`-x db_url=...` na linha de comando, e por fim DML_DATABASE_URL (mesma da aplicação).
"""
from alembic import context

import app.models  # noqa: F401  (registra todas as tabelas em Base.metadata)
from app.config import get_settings
from app.db import Base
from app.dbtools.sqlite_util import migration_engine

config = context.config
target_metadata = Base.metadata

# SQLite não suporta a maior parte dos ALTER TABLE: o modo "batch" recria a tabela
# copiando os dados, dentro de uma transação.
COMMON = dict(target_metadata=target_metadata, render_as_batch=True,
              # migration_engine emite BEGIN manualmente: no SQLite o DDL é desfeito em caso de erro
              transactional_ddl=True, compare_type=True,
              compare_server_default=True)


def _url() -> str:
    return context.get_x_argument(as_dictionary=True).get("db_url") or get_settings().database_url


def run_offline() -> None:
    context.configure(url=_url(), literal_binds=True, dialect_opts={"paramstyle": "named"}, **COMMON)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:  # chamado por app/dbtools/migrations.py (que cuida das FKs e do commit)
        context.configure(connection=connection, **COMMON)
        with context.begin_transaction():
            context.run_migrations()
        return
    # FKs desligadas + DDL transacional: ver app/dbtools/sqlite_util.migration_engine.
    engine = migration_engine(_url())
    with engine.connect() as conn:
        context.configure(connection=conn, **COMMON)
        with context.begin_transaction():
            context.run_migrations()
        conn.commit()
        problems = conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise RuntimeError(f"Migração deixou referências inválidas: {problems[:5]}")


if context.is_offline_mode():
    run_offline()
else:
    run_online()
