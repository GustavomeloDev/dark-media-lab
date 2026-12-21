"""Utilidades de SQLite compartilhadas por migrações e backup."""
import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.pool import NullPool

SQLITE_MAGIC = b"SQLite format 3\x00"


class DatabaseToolError(RuntimeError):
    """Erro com mensagem pronta para o usuário."""


def human_size(n: int | float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024


def sqlite_path(url: str) -> Path:
    u = make_url(url)
    if not u.drivername.startswith("sqlite"):
        raise DatabaseToolError("Backup/restauração disponíveis apenas para SQLite.")
    if not u.database or u.database == ":memory:":
        raise DatabaseToolError("Banco em memória não tem arquivo para backup.")
    return Path(u.database).expanduser().resolve()


def connect_ro(path: Path) -> sqlite3.Connection:
    """Conexão SOMENTE LEITURA (não cria arquivo, não altera nada)."""
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def has_sqlite_header(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(16) == SQLITE_MAGIC
    except OSError:
        return False


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _rows(conn, sql: str) -> list[tuple]:
    if hasattr(conn, "exec_driver_sql"):
        return [tuple(r) for r in conn.exec_driver_sql(sql).fetchall()]
    return [tuple(r) for r in conn.execute(sql).fetchall()]


def schema_signature(conn) -> dict[str, dict]:
    """Assinatura ESTRUTURAL das tabelas (colunas, tipos, nulidade, padrões, chaves primárias,
    chaves estrangeiras, índices/unicidade). Independe de espaços, aspas ou ordem das
    restrições no SQL, então não depende da versão do SQLAlchemy que criou o banco."""
    sig = {}
    tables = [r[0] for r in _rows(conn, "SELECT name FROM sqlite_master WHERE type='table' "
                                        "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'")]
    for t in sorted(tables):
        cols = sorted((c[1], (c[2] or "").upper().replace(" ", ""), c[3], c[4], c[5])
                      for c in _rows(conn, f"PRAGMA table_info({_q(t)})"))
        fks = sorted((f[2], f[3], f[4], f[5], f[6]) for f in _rows(conn, f"PRAGMA foreign_key_list({_q(t)})"))
        idx = []
        for i in _rows(conn, f"PRAGMA index_list({_q(t)})"):
            icols = tuple(c[2] for c in sorted(_rows(conn, f"PRAGMA index_info({_q(i[1])})")))
            name = i[1] if i[3] == "c" else ""  # índices automáticos têm nome gerado
            idx.append((name, bool(i[2]), i[3], icols))
        sig[t] = {"colunas": cols, "fks": fks, "indices": sorted(idx)}
    extra = _rows(conn, "SELECT type, name FROM sqlite_master WHERE type IN ('view','trigger')")
    for typ, name in extra:
        sig[f"{typ}:{name}"] = {}
    return sig


def migration_engine(url: str) -> Engine:
    """Engine dedicado às migrações.

    - Chaves estrangeiras DESLIGADAS: no modo batch o SQLite recria tabelas (DROP + RENAME);
      com FKs ligadas, um ON DELETE CASCADE apagaria registros filhos.
    - DDL transacional: o driver sqlite3 do Python faz commit implícito antes de DDL; aqui o
      BEGIN é emitido manualmente, então uma migração que falha é desfeita por inteiro.
    """
    engine = create_engine(url, poolclass=NullPool)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def _connect(dbapi_conn, _):
            dbapi_conn.isolation_level = None
            dbapi_conn.execute("PRAGMA foreign_keys=OFF")

        @event.listens_for(engine, "begin")
        def _begin(conn):
            conn.exec_driver_sql("BEGIN")
    return engine
