"""Backup, verificação e restauração do banco SQLite.

Usa a API de backup do próprio SQLite (`sqlite3.Connection.backup`), que copia página a
página de forma consistente mesmo com o banco aberto pela aplicação, em vez de copiar o
arquivo (o que poderia capturar uma escrita pela metade).
"""
import logging
import os
import re
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.dbtools.sqlite_util import DatabaseToolError, connect_ro, has_sqlite_header, schema_signature, sqlite_path

log = logging.getLogger(__name__)
CONFIRM_WORD = "RESTAURAR"
NAME_RE = re.compile(r"^dml-(\d{8}-\d{6}-\d{6})(?:-([a-z0-9-]{1,40}))?\.db$")


class RestoreError(DatabaseToolError):
    pass


@dataclass
class VerifyResult:
    ok: bool
    errors: list[str] = field(default_factory=list)
    revision: str | None = None
    legacy: bool = False
    counts: dict[str, int] = field(default_factory=dict)  # só as tabelas da v0.1
    has_account: bool = False

    @property
    def total_rows(self) -> int:
        return sum(self.counts.values())


def password_notice(check: VerifyResult, restored: bool = False) -> str:
    """Aviso sobre a conta de login ao restaurar este backup: a senha daquela época volta a valer."""
    if not check.has_account:
        cmd = "python -m app.auth criar-usuario"
        return (f"O backup não tinha conta de administrador. Crie uma no terminal: {cmd}" if restored else
                f"Este backup não tem conta de administrador. Depois de restaurar, crie uma no terminal: {cmd}")
    cmd = "python -m app.auth redefinir-senha"
    return (f"A senha de login agora é a que valia quando o backup foi feito. Se não lembrar dela, rode no terminal: {cmd}"
            if restored else "A senha de login voltará a ser a que valia quando este backup foi feito. Se não lembrar "
                             f"dela, depois de restaurar rode no terminal: {cmd}")


@dataclass
class BackupInfo:
    path: Path
    size: int
    created_at: datetime
    label: str
    check: VerifyResult

    @property
    def name(self) -> str:
        return self.path.name


def _label(label: str) -> str:
    clean = re.sub(r"[^a-z0-9-]+", "-", (label or "manual").lower()).strip("-")[:40]
    return clean or "manual"


def verify_file(path: Path, full: bool = True) -> VerifyResult:
    """Valida um arquivo de banco/backup sem modificá-lo (conexão somente leitura)."""
    from app.dbtools.migrations import baseline_schema, baseline_tables, schema_differences, script_directory

    path = Path(path)
    if not path.is_file():
        return VerifyResult(False, ["Arquivo não encontrado."])
    if path.stat().st_size == 0 or not has_sqlite_header(path):
        return VerifyResult(False, ["Não é um arquivo de banco SQLite."])
    res = VerifyResult(True)
    try:
        conn = connect_ro(path)
    except sqlite3.Error as e:
        return VerifyResult(False, [f"Não foi possível abrir: {e}"])
    try:
        check = conn.execute("PRAGMA integrity_check" if full else "PRAGMA quick_check").fetchall()
        if check != [("ok",)]:
            res.errors.append("Falha de integridade: " + "; ".join(str(r[0]) for r in check[:5]))
        fk = conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            res.errors.append(f"{len(fk)} referência(s) quebrada(s) entre tabelas.")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        missing = baseline_tables() - tables
        if missing:
            res.errors.append("Tabelas ausentes: " + ", ".join(sorted(missing)))
        if "alembic_version" in tables:
            row = conn.execute("SELECT version_num FROM alembic_version").fetchone()
            res.revision = row[0] if row else None
            known = {r.revision for r in script_directory().walk_revisions()}
            if res.revision not in known:
                res.errors.append(f"Revisão '{res.revision}' desconhecida por esta versão do sistema.")
        else:
            res.legacy = True
            diffs = schema_differences(schema_signature(conn), baseline_schema())
            if diffs and not missing:
                res.errors.append("Esquema sem versão e diferente da v0.1: " + "; ".join(diffs[:5]))
        for t in sorted(tables & baseline_tables()):
            res.counts[t] = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        res.has_account = "users" in tables and conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None
    except sqlite3.DatabaseError as e:
        res.errors.append(f"Arquivo corrompido: {e}")
    finally:
        conn.close()
    res.ok = not res.errors
    return res


def _copy_into(src_path: Path, dst_path: Path) -> None:
    """Copia todo o conteúdo de src para dst usando a API de backup do SQLite."""
    src = connect_ro(src_path)
    dst = sqlite3.connect(dst_path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _unique_target(dest_dir: Path, label: str) -> Path:
    while True:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        p = dest_dir / f"dml-{stamp}-{label}.db"
        if not p.exists():
            return p


def _publish(tmp: Path, final: Path) -> None:
    """Move o temporário para o nome final SEM sobrescrever nada."""
    try:
        os.link(tmp, final)  # atômico e falha com FileExistsError se `final` existir
    except FileExistsError:
        raise
    except OSError:  # sistema de arquivos sem hard link (ex.: alguns FAT/rede)
        with open(final, "xb") as out, open(tmp, "rb") as src:  # "x": nunca sobrescreve
            while chunk := src.read(1 << 20):
                out.write(chunk)
    tmp.unlink()


def create_backup(url_or_path, dest_dir: Path | None, label: str = "manual", allow_invalid: bool = False) -> BackupInfo:
    """Cria um backup verificado com nome único. Nunca sobrescreve backups existentes."""
    db = Path(url_or_path) if isinstance(url_or_path, Path) else sqlite_path(url_or_path)
    if not db.is_file():
        raise DatabaseToolError(f"Banco não encontrado: {db}")
    dest_dir = Path(dest_dir) if dest_dir else db.parent / "backups"
    dest_dir.mkdir(parents=True, exist_ok=True)
    if not os.access(dest_dir, os.W_OK):
        raise DatabaseToolError(f"Sem permissão de escrita em {dest_dir}")
    label = _label(label)
    tmp = dest_dir / f".tmp-{uuid.uuid4().hex}.db"
    try:
        _copy_into(db, tmp)
        check = verify_file(tmp, full=True)
        if not check.ok:
            if not allow_invalid:
                raise DatabaseToolError("O backup gerado não passou na verificação: " + "; ".join(check.errors))
            label = _label(label + "-com-falhas")
        final = _unique_target(dest_dir, label)
        _publish(tmp, final)
    finally:
        if tmp.exists():
            tmp.unlink()
    log.info("backup criado: %s (%s bytes, válido=%s)", final, final.stat().st_size, check.ok)
    return BackupInfo(final, final.stat().st_size, datetime.now(), label, check)


def describe(path: Path, full: bool = False) -> BackupInfo:
    m = NAME_RE.match(path.name)
    created = (datetime.strptime(m.group(1), "%Y%m%d-%H%M%S-%f") if m
               else datetime.fromtimestamp(path.stat().st_mtime))
    return BackupInfo(path, path.stat().st_size, created, (m.group(2) or "") if m else "", verify_file(path, full=full))


def list_backups(dest_dir: Path) -> list[BackupInfo]:
    if not dest_dir.is_dir():
        return []
    items = [describe(p) for p in dest_dir.glob("*.db") if p.is_file() and not p.name.startswith(".tmp-")]
    return sorted(items, key=lambda b: b.created_at, reverse=True)


def resolve_backup(dest_dir: Path, name: str) -> Path:
    """Aceita apenas um nome de arquivo dentro da pasta de backups (evita caminhos arbitrários)."""
    if not name or Path(name).name != name or not name.endswith(".db"):
        raise RestoreError("Nome de backup inválido.")
    p = (dest_dir / name).resolve()
    if p.parent != dest_dir.resolve() or not p.is_file():
        raise RestoreError("Backup não encontrado na pasta de backups.")
    return p


@dataclass
class RestoreResult:
    restored_from: Path
    safety_backup: BackupInfo | None
    check: VerifyResult
    note: str = ""


def restore_backup(backup_file: Path, url_or_path, backup_dir: Path | None, confirmation: str) -> RestoreResult:
    """Substitui o conteúdo do banco pelo backup, com todas as salvaguardas:
    confirmação explícita -> validação completa do backup -> backup automático do banco
    atual -> cópia via API do SQLite -> verificação do resultado (com reversão se falhar)."""
    if (confirmation or "").strip() != CONFIRM_WORD:
        raise RestoreError(f"Restauração não confirmada: digite exatamente {CONFIRM_WORD}.")
    db = Path(url_or_path) if isinstance(url_or_path, Path) else sqlite_path(url_or_path)
    backup_file = Path(backup_file).resolve()
    if backup_file == db:
        raise RestoreError("O arquivo escolhido é o próprio banco em uso.")
    check = verify_file(backup_file, full=True)
    if not check.ok:
        raise RestoreError("Backup inválido, nada foi alterado: " + "; ".join(check.errors))

    safety = None
    if db.is_file():
        safety = create_backup(db, backup_dir, label="pre-restauracao", allow_invalid=True)
    else:
        db.parent.mkdir(parents=True, exist_ok=True)

    _copy_into(backup_file, db)

    after = verify_file(db, full=True)
    if not after.ok:
        if safety and safety.check.ok:
            _copy_into(safety.path, db)
        raise RestoreError("Banco restaurado não passou na verificação; o estado anterior foi reposto. "
                           + "; ".join(after.errors))
    note = ""
    if after.legacy:
        note = "Backup da v0.1 (sem versão): será marcado com a linha de base automaticamente."
    log.info("restaurado de %s (backup de segurança: %s)", backup_file, safety.path if safety else "-")
    return RestoreResult(backup_file, safety, after, note)
