"""Migrações com Alembic, com regras de segurança.

Estados possíveis de um banco:
  vazio        -> sem tabelas: cria pelo histórico de migrações (não destrutivo).
  legado       -> criado pela v0.1 (create_all), sem controle de versão, esquema IDÊNTICO à
                  linha de base: é apenas marcado (stamp) com a revisão 0001. Nada é recriado.
  atualizado   -> versionado e na revisão mais recente.
  pendente     -> versionado, com migrações a aplicar. NUNCA aplicadas automaticamente.
  desconhecido -> tabelas diferentes da linha de base, ou revisão que este código não conhece.
"""
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlalchemy.pool import StaticPool

import sqlite3

from sqlalchemy.exc import DatabaseError

from app.dbtools.sqlite_util import DatabaseToolError, migration_engine, schema_signature, sqlite_path

log = logging.getLogger(__name__)
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
BASELINE = "0001"


class DatabaseNotReady(DatabaseToolError):
    """O banco precisa de ação manual antes de a aplicação iniciar."""


def alembic_config(url: str = "sqlite://") -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def script_directory() -> ScriptDirectory:
    return ScriptDirectory.from_config(alembic_config())


def head_revision() -> str:
    return script_directory().get_current_head()


@lru_cache(maxsize=1)
def baseline_schema() -> dict[str, dict]:
    """Esquema de referência da v0.1, obtido aplicando a migração 0001 num banco em memória."""
    engine = create_engine("sqlite://", poolclass=StaticPool)
    alembic_log = logging.getLogger("alembic")
    level = alembic_log.level
    alembic_log.setLevel(logging.WARNING)  # cálculo interno: não poluir o log com "Running upgrade"
    try:
        with engine.connect() as conn:
            cfg = alembic_config()
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, BASELINE)
            conn.commit()
            sig = schema_signature(conn)
    finally:
        alembic_log.setLevel(level)
        engine.dispose()
    return sig


def baseline_tables() -> set[str]:
    return {n for n in baseline_schema() if ":" not in n}


def schema_differences(actual: dict[str, dict], expected: dict[str, dict]) -> list[str]:
    diffs = [f"falta: {n}" for n in sorted(set(expected) - set(actual))]
    diffs += [f"a mais: {n}" for n in sorted(set(actual) - set(expected))]
    for n in sorted(set(actual) & set(expected)):
        for part in ("colunas", "fks", "indices"):
            if actual[n].get(part) != expected[n].get(part):
                diffs.append(f"{n}: {part} diferentes")
    return diffs


@dataclass
class DbState:
    kind: str
    current: str | None
    head: str
    pending: list[tuple[str, str, bool | None]] = field(default_factory=list)  # (rev, descrição, destrutiva)
    problems: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return {"vazio": "Vazio (será criado)", "legado": "v0.1 sem versão (pode ser marcado)",
                "atualizado": "Atualizado", "pendente": "Migração pendente",
                "desconhecido": "Estrutura não reconhecida"}[self.kind]


def _pending(current: str | None) -> list[tuple[str, str, bool | None]]:
    script = script_directory()
    revs = list(script.iterate_revisions("head", current or "base"))
    revs.reverse()
    return [(r.revision, (r.doc or "").strip().splitlines()[0] if r.doc else "", getattr(r.module, "destructive", None))
            for r in revs]


def inspect_state(url: str) -> DbState:
    head = head_revision()
    try:
        path = sqlite_path(url)
        if not path.exists() or path.stat().st_size == 0:
            return DbState("vazio", None, head, _pending(None))
    except DatabaseToolError:
        pass  # outro SGBD ou memória: inspeciona pela conexão
    engine = migration_engine(url)
    try:
        with engine.connect() as conn:
            tables = set(inspect(conn).get_table_names()) - {"alembic_version"}
            current = MigrationContext.configure(conn).get_current_revision()
            if current:
                if current not in {r.revision for r in script_directory().walk_revisions()}:
                    return DbState("desconhecido", current, head, problems=[
                        f"Revisão {current} não existe neste código (banco de uma versão mais nova?)."])
                pending = _pending(current)
                return DbState("pendente" if pending else "atualizado", current, head, pending)
            if not tables:
                return DbState("vazio", None, head, _pending(None))
            diffs = schema_differences(schema_signature(conn), baseline_schema())
            if diffs:
                return DbState("desconhecido", None, head, problems=diffs)
            return DbState("legado", None, head, _pending(BASELINE))
    except (DatabaseError, sqlite3.DatabaseError) as e:
        return DbState("desconhecido", None, head, problems=[f"Arquivo ilegível ou corrompido: {e}"])
    finally:
        engine.dispose()


def _run(url: str, action) -> None:
    engine = migration_engine(url)
    try:
        with engine.connect() as conn:
            cfg = alembic_config(url)
            cfg.attributes["connection"] = conn
            action(cfg)
            conn.commit()
            bad = conn.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise DatabaseToolError(f"Referências inválidas após migração: {bad[:5]}")
    finally:
        engine.dispose()


def migrate(url: str, backup_dir: Path | None, allow_destructive: bool = False) -> dict:
    """Leva o banco à revisão mais recente com segurança. Retorna o que foi feito."""
    from app.dbtools import backup as bk

    state = inspect_state(url)
    if state.kind == "desconhecido":
        raise DatabaseNotReady("Estrutura do banco não reconhecida; nada foi alterado. "
                               + "; ".join(state.problems[:6]))
    if state.kind == "atualizado":
        return {"action": "nenhuma", "revision": state.current, "backup": None}
    for rev, doc, destructive in state.pending:
        if destructive is None:
            raise DatabaseNotReady(f"Migração {rev} ({doc}) não declara se é destrutiva; classifique-a antes.")
        if destructive and not allow_destructive:
            raise DatabaseNotReady(f"Migração {rev} ({doc}) é DESTRUTIVA. Revise e rode "
                                   "`python -m app.dbtools migrar --permitir-destrutiva` após um backup.")
    if state.kind == "vazio":
        try:
            sqlite_path(url).parent.mkdir(parents=True, exist_ok=True)
        except DatabaseToolError:
            pass
        _run(url, lambda cfg: command.upgrade(cfg, "head"))
        log.info("banco novo criado na revisão %s", head_revision())
        return {"action": "criado", "revision": head_revision(), "backup": None}

    backup = bk.create_backup(url, backup_dir, label="antes-migracao")
    if state.kind == "legado":
        _run(url, lambda cfg: command.stamp(cfg, BASELINE))
        log.info("banco v0.1 marcado com a linha de base %s (backup: %s)", BASELINE, backup.path)
    if state.kind == "legado" and not state.pending:
        return {"action": "marcado", "revision": BASELINE, "backup": backup}
    _run(url, lambda cfg: command.upgrade(cfg, "head"))
    log.info("banco migrado para %s (backup: %s)", head_revision(), backup.path)
    return {"action": "migrado", "revision": head_revision(), "backup": backup}


def legacy_result_message(result: dict) -> str:
    """Descreve o que `migrate` fez com um banco/backup da v0.1 (revisão resultante real)."""
    if result.get("action") == "migrado":
        return (f"Backup da v0.1 marcado com a linha de base ({BASELINE}) e atualizado até a revisão "
                f"{result['revision']} (backup antes da migração: {result['backup'].path.name}).")
    return f"Backup da v0.1 marcado com a linha de base (revisão {result.get('revision', BASELINE)})."


def prepare_database(url: str, backup_dir: Path | None) -> DbState:
    """Chamado na inicialização. Só executa ações NÃO destrutivas:
    criar banco vazio e marcar banco v0.1 (com backup antes). Migrações pendentes
    exigem o comando manual `python -m app.dbtools migrar`."""
    state = inspect_state(url)
    if state.kind == "vazio":
        migrate(url, backup_dir)
    elif state.kind == "legado" and not state.pending:
        migrate(url, backup_dir)
    elif state.kind in ("pendente", "legado"):
        revs = ", ".join(f"{r} ({'DESTRUTIVA' if d else 'não destrutiva' if d is False else 'não classificada'})"
                         for r, _, d in state.pending)
        raise DatabaseNotReady(f"O banco precisa ser migrado ({revs}). Rode: python -m app.dbtools migrar "
                               "(um backup é criado antes).")
    elif state.kind == "desconhecido":
        raise DatabaseNotReady("Estrutura do banco não reconhecida; a aplicação não vai alterá-lo. "
                               + "; ".join(state.problems[:6]))
    return inspect_state(url)
