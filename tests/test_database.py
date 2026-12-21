"""Migrações (Alembic), backup e restauração do SQLite."""
import hashlib
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import models
from app.config import Settings
from app.db import Base
from app.dbtools import backup as bk
from app.dbtools import migrations as mig
from app.dbtools.__main__ import main as cli
from app.dbtools.sqlite_util import DatabaseToolError, schema_signature
from app.main import create_app
from app.seed import seed_channels

from .conftest import add_user, make_client, open_session

FIX = Path(__file__).parent / "fixtures"
MIGRATIONS_SRC = Path(mig.__file__).resolve().parent.parent / "migrations"
REAL_HEAD = mig.head_revision()  # revisão mais recente do projeto (antes de qualquer monkeypatch)
TEST_REV = "9001"  # migrações de teste se encadeiam DEPOIS da revisão real mais recente
ADDED_TABLES = ("users", "sessions", "login_attempts")  # criadas pelas migrações 0002 e 0003


# ---------------------------------------------------------------- utilitários
def url(p: Path) -> str:
    return f"sqlite:///{p}"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def dump(p: Path) -> dict[str, list[tuple]]:
    """Todo o conteúdo de todas as tabelas (para comparar registro a registro)."""
    c = sqlite3.connect(p)
    try:
        tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                          "AND name NOT LIKE 'sqlite_%' AND name != 'alembic_version'")]
        return {t: c.execute(f'SELECT * FROM "{t}" ORDER BY rowid').fetchall() for t in sorted(tables)}
    finally:
        c.close()


def revision(p: Path) -> str | None:
    c = sqlite3.connect(p)
    try:
        return c.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    except sqlite3.OperationalError:
        return None
    finally:
        c.close()


def integrity(p: Path) -> bool:
    c = sqlite3.connect(p)
    try:
        return c.execute("PRAGMA integrity_check").fetchall() == [("ok",)] and not c.execute(
            "PRAGMA foreign_key_check").fetchall()
    finally:
        c.close()


def populate(p: Path, extra_title: str = "Pauta de teste") -> None:
    """Insere registros relacionados (canal -> pauta -> gancho/roteiro/cena)."""
    engine = create_engine(url(p))
    with Session(engine) as s:
        seed_channels(s)
        ch = s.query(models.Channel).first()
        pauta = models.Pauta(channel_id=ch.id, title=extra_title, angle="ângulo", key_facts="fato 1\nfato 2")
        s.add(pauta)
        s.flush()
        s.add(models.Hook(pauta_id=pauta.id, text="Gancho com acentuação: ção"))
        script = models.Script(pauta_id=pauta.id, duration_preset="short_60", title="Roteiro")
        s.add(script)
        s.flush()
        s.add(models.Scene(script_id=script.id, position=1, beat="gancho", narration="Cena 1"))
        s.commit()
    engine.dispose()


def make_legacy(p: Path, with_data: bool = True) -> Path:
    """Banco idêntico ao de uma instalação v0.1 (sem alembic_version)."""
    c = sqlite3.connect(p)
    c.executescript((FIX / "schema_v0_1.sql").read_text(encoding="utf-8"))
    c.close()
    if with_data:
        populate(p)
    return p


def write_test_migration(versions: Path, rev: str, body: str, destructive="False", down=REAL_HEAD) -> Path:
    """Grava uma revisão de teste. O texto tem acentos de propósito."""
    f = versions / f"{rev}_teste.py"
    f.write_text(
        f'"""Migração de teste {rev}"""\nimport sqlalchemy as sa\nfrom alembic import op\n\n'
        f'revision = "{rev}"\ndown_revision = "{down}"\nbranch_labels = None\ndepends_on = None\n'
        f"destructive = {destructive}\n\n\ndef upgrade():\n{body}\n\n\ndef downgrade():\n    pass\n",
        encoding="utf-8")  # Alembic/Python leem .py como UTF-8 (PEP 3120); nunca usar o padrão do SO
    return f


@pytest.fixture
def migdir(tmp_path, monkeypatch):
    """Cópia isolada das migrações, para adicionar revisões de teste."""
    d = tmp_path / "migs"
    shutil.copytree(MIGRATIONS_SRC, d, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(mig, "MIGRATIONS_DIR", d)

    def add(rev: str, body: str, destructive="False", down=REAL_HEAD):
        return write_test_migration(d / "versions", rev, body, destructive, down)
    return add


# ------------------------------------------- regressão: codificação das migrações de teste
def test_generated_test_migration_is_strict_utf8_and_loads(migdir):
    f = migdir(TEST_REV, '    op.execute("SELECT \'migração com acentuação\'")')
    text = f.read_bytes().decode("utf-8", errors="strict")  # falha se não for UTF-8 válido
    assert f'"""Migração de teste {TEST_REV}"""' in text and "acentuação" in text
    compile(f.read_bytes(), str(f), "exec")  # o Python lê bytes de .py como UTF-8
    assert mig.head_revision() == TEST_REV  # carregado pelo Alembic (onde o erro do Windows ocorria)


def test_test_migration_loads_when_default_encoding_is_not_utf8(tmp_path):
    """Roda o gerador num processo cuja codificação padrão NÃO é UTF-8 (ASCII no Linux,
    página ANSI no Windows). Detecta a volta do bug mesmo numa máquina Linux com UTF-8."""
    script = (  # só ASCII: com locale ASCII, argumentos não ASCII não são decodificáveis
        "import locale, shutil, sys\n"
        "from pathlib import Path\n"
        "from alembic.config import Config\n"
        "from alembic.script import ScriptDirectory\n"
        "from tests.test_database import MIGRATIONS_SRC, write_test_migration\n"
        "d = Path('migs')\n"
        "shutil.copytree(MIGRATIONS_SRC, d, ignore=shutil.ignore_patterns('__pycache__'))\n"
        "write_test_migration(d / 'versions', '9001', '    pass')\n"
        "cfg = Config()\n"
        "cfg.set_main_option('script_location', str(d.resolve()))\n"
        "print(locale.getpreferredencoding(False), sys.flags.utf8_mode,\n"
        "      ScriptDirectory.from_config(cfg).get_current_head())\n")
    root = Path(__file__).resolve().parent.parent
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LC_", "PYTHONUTF8", "PYTHONIOENCODING"))}
    env.update(PYTHONUTF8="0", PYTHONCOERCECLOCALE="0", LC_ALL="C", LANG="C",
               PYTHONPATH=os.pathsep.join(filter(None, [str(root), os.environ.get("PYTHONPATH", "")])))
    r = subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=env, capture_output=True, timeout=120)
    out, err = r.stdout.decode(errors="backslashreplace"), r.stderr.decode(errors="backslashreplace")
    assert r.returncode == 0, err[-2000:]
    encoding, utf8_mode, head = out.split()
    assert utf8_mode == "0" and head == TEST_REV, out
    text = (tmp_path / "migs" / "versions" / f"{TEST_REV}_teste.py").read_bytes().decode("utf-8", errors="strict")
    assert f"Migração de teste {TEST_REV}" in text


# ---------------------------------------------------------------- migrações
def test_new_database_is_created_by_migrations(tmp_path):
    db = tmp_path / "novo.db"
    assert mig.inspect_state(url(db)).kind == "vazio"
    assert not db.exists(), "inspecionar não deve criar arquivo"
    r = mig.migrate(url(db), tmp_path / "bk")
    assert r["action"] == "criado" and r["backup"] is None
    assert revision(db) == mig.head_revision()
    assert mig.inspect_state(url(db)).kind == "atualizado"
    assert integrity(db)


def test_head_schema_matches_sqlalchemy_models(tmp_path):
    db = tmp_path / "novo.db"
    mig.migrate(url(db), None)
    engine = create_engine(url(db))
    with engine.connect() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn, opts={"compare_type": True}), Base.metadata)
    engine.dispose()
    assert diffs == [], "modelos alterados sem migração: rode `alembic revision --autogenerate`"


def test_baseline_is_structurally_identical_to_v0_1(tmp_path):
    legacy = make_legacy(tmp_path / "legado.db", with_data=False)
    c = sqlite3.connect(legacy)
    assert schema_signature(c) == mig.baseline_schema()
    c.close()


def test_existing_v0_1_database_needs_manual_migration_and_keeps_records(tmp_path):
    """Com migrações além da linha de base, um banco v0.1 não é mais marcado sozinho na
    inicialização: a aplicação recusa e o `migrar` marca + aplica tudo, com backup antes."""
    db = make_legacy(tmp_path / "dml.db")
    before, h = dump(db), sha(db)
    assert sum(len(v) for v in before.values()) >= 6
    with pytest.raises(mig.DatabaseNotReady, match="migrar"):
        mig.prepare_database(url(db), tmp_path / "bk")
    assert sha(db) == h and not (tmp_path / "bk").exists(), "a inicialização não altera nada"
    r = mig.migrate(url(db), tmp_path / "bk")
    assert r["action"] == "migrado" and revision(db) == REAL_HEAD
    after = dump(db)
    assert [after.pop(t) for t in ADDED_TABLES] == [[], [], []]
    assert after == before, "nenhum registro muda; só as tabelas novas (vazias) são criadas"
    backups = bk.list_backups(tmp_path / "bk")
    assert len(backups) == 1 and backups[0].label == "antes-migracao" and backups[0].check.ok
    assert dump(backups[0].path) == before
    assert integrity(db)


def test_app_startup_on_existing_database_keeps_data(tmp_path, test_password_hash):
    db = make_legacy(tmp_path / "dml.db")
    before, h = dump(db), sha(db)
    s = Settings(database_url=url(db), log_dir=tmp_path / "logs", backup_dir=tmp_path / "bk", request_delay=0)
    with pytest.raises(mig.DatabaseNotReady):
        create_app(s)  # migração pendente: não inicia e não altera o banco
    assert sha(db) == h
    mig.migrate(url(db), tmp_path / "bk")
    app = create_app(s)
    add_user(app, test_password_hash)
    client = make_client(app, open_session(app))
    assert client.get("/pautas").status_code == 200
    assert "Pauta de teste" in client.get("/pautas").text
    client.app.state.db.engine.dispose()
    after = dump(db)
    assert len(after.pop("users")) == 1 and len(after.pop("sessions")) == 1 and after.pop("login_attempts") == []
    assert after == before  # seed_channels não duplica: canais já existiam


def test_unknown_schema_is_refused_and_untouched(tmp_path):
    db = make_legacy(tmp_path / "dml.db")
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE coisa_nova (id INTEGER PRIMARY KEY)")
    c.commit()
    c.close()
    h = sha(db)
    assert mig.inspect_state(url(db)).kind == "desconhecido"
    with pytest.raises(mig.DatabaseNotReady):
        mig.prepare_database(url(db), tmp_path / "bk")
    with pytest.raises(mig.DatabaseNotReady):
        mig.migrate(url(db), tmp_path / "bk")
    assert sha(db) == h and not (tmp_path / "bk").exists()


def test_corrupted_file_is_reported_not_overwritten(tmp_path):
    db = tmp_path / "dml.db"
    db.write_bytes(b"isto nao e um banco" * 100)
    h = sha(db)
    assert mig.inspect_state(url(db)).kind == "desconhecido"
    with pytest.raises(mig.DatabaseNotReady):
        mig.prepare_database(url(db), tmp_path / "bk")
    assert sha(db) == h


def test_pending_migration_is_not_applied_at_startup(tmp_path, migdir):
    db = tmp_path / "dml.db"
    mig.migrate(url(db), None)
    migdir(TEST_REV, '    op.add_column("pautas", sa.Column("extra", sa.Text(), nullable=True))')
    h = sha(db)
    with pytest.raises(mig.DatabaseNotReady, match="migrar"):
        mig.prepare_database(url(db), tmp_path / "bk")
    assert sha(db) == h and revision(db) == REAL_HEAD


def test_manual_migration_preserves_records_even_when_table_is_rebuilt(tmp_path, migdir):
    """Recria a tabela `channels` (pai com ON DELETE CASCADE): sem FKs desligadas, isso apagaria pautas."""
    db = tmp_path / "dml.db"
    mig.migrate(url(db), None)
    populate(db)
    before = dump(db)
    migdir(TEST_REV, '    with op.batch_alter_table("channels", recreate="always") as b:\n'
                   '        b.add_column(sa.Column("extra", sa.Text(), nullable=True))')
    r = mig.migrate(url(db), tmp_path / "bk")
    assert r["action"] == "migrado" and revision(db) == TEST_REV
    after = dump(db)
    for t, rows in before.items():
        if t != "channels":
            assert after[t] == rows, f"registros alterados em {t}"
    assert [row[:-1] for row in after["channels"]] == before["channels"]
    assert integrity(db)
    assert r["backup"].check.ok and dump(r["backup"].path) == before


@pytest.mark.parametrize("flag", ["True", "None"])
def test_destructive_or_unclassified_migration_is_refused(tmp_path, migdir, flag):
    db = tmp_path / "dml.db"
    mig.migrate(url(db), None)
    populate(db)
    migdir(TEST_REV, '    op.drop_table("scenes")', destructive=flag)
    h = sha(db)
    with pytest.raises(mig.DatabaseNotReady):
        mig.migrate(url(db), tmp_path / "bk")
    assert sha(db) == h and not (tmp_path / "bk").exists()
    if flag == "True":
        mig.migrate(url(db), tmp_path / "bk", allow_destructive=True)  # só com autorização explícita
        assert revision(db) == TEST_REV and "scenes" not in dump(db)


def test_failed_migration_is_rolled_back_entirely(tmp_path, migdir):
    db = tmp_path / "dml.db"
    mig.migrate(url(db), None)
    populate(db)
    before = dump(db)
    migdir(TEST_REV, '    op.create_table("temp_x", sa.Column("id", sa.Integer, primary_key=True))\n'
                   '    op.execute("DELETE FROM hooks")\n'
                   '    raise RuntimeError("falha no meio da migração")')
    with pytest.raises(RuntimeError):
        mig.migrate(url(db), tmp_path / "bk")
    assert revision(db) == REAL_HEAD and dump(db) == before and "temp_x" not in dump(db)


# ---------------------------------------------------------------- backup
@pytest.fixture
def live(tmp_path):
    db = tmp_path / "dml.db"
    mig.migrate(url(db), None)
    populate(db)
    return db


def test_backup_is_valid_unique_and_never_overwrites(live, tmp_path):
    dest = tmp_path / "bk"
    b1 = bk.create_backup(url(live), dest, label="Meu Backup!")
    assert bk.NAME_RE.match(b1.name) and b1.name.endswith("-meu-backup.db")
    assert b1.check.ok and dump(b1.path) == dump(live) and integrity(b1.path)
    h1 = sha(b1.path)
    b2 = bk.create_backup(url(live), dest)
    b3 = bk.create_backup(url(live), dest)
    assert len({b1.path, b2.path, b3.path}) == 3
    assert sha(b1.path) == h1
    assert [b.name for b in bk.list_backups(dest)] == [b3.name, b2.name, b1.name]
    assert not list(dest.glob(".tmp-*"))


def test_publish_refuses_to_overwrite(tmp_path):
    final = tmp_path / "dml-x.db"
    final.write_bytes(b"original")
    tmp = tmp_path / ".tmp-1.db"
    tmp.write_bytes(b"novo")
    with pytest.raises(FileExistsError):
        bk._publish(tmp, final)
    assert final.read_bytes() == b"original"


def test_backup_to_custom_destination(live, tmp_path):
    dest = tmp_path / "outro" / "disco"
    b = bk.create_backup(url(live), dest)
    assert b.path.parent == dest and b.check.ok


def test_backup_of_missing_database_fails(tmp_path):
    with pytest.raises(DatabaseToolError):
        bk.create_backup(url(tmp_path / "nao_existe.db"), tmp_path / "bk")


def test_backup_of_legacy_database_is_valid(tmp_path):
    db = make_legacy(tmp_path / "dml.db")
    b = bk.create_backup(url(db), tmp_path / "bk")
    assert b.check.ok and b.check.legacy and b.check.revision is None


def _corrupt(src: Path, dst: Path) -> Path:
    data = bytearray(src.read_bytes())
    page = 4096
    for i in range(page, len(data) - page, 37):  # estraga as páginas internas, mantém o cabeçalho
        data[i] = (data[i] + 101) % 256
    dst.write_bytes(bytes(data))
    return dst


def test_verify_rejects_invalid_files(live, tmp_path):
    txt = tmp_path / "texto.db"
    txt.write_text("não sou sqlite", encoding="utf-8")
    empty = tmp_path / "vazio.db"
    empty.touch()
    other = tmp_path / "outro_app.db"
    c = sqlite3.connect(other)
    c.execute("CREATE TABLE clientes (id INTEGER PRIMARY KEY)")
    c.commit()
    c.close()
    future = tmp_path / "futuro.db"
    shutil.copy(live, future)
    c = sqlite3.connect(future)
    c.execute("UPDATE alembic_version SET version_num='9999'")
    c.commit()
    c.close()
    corrupt = _corrupt(live, tmp_path / "corrompido.db")
    for f in (txt, empty, other, future, corrupt, tmp_path / "inexistente.db"):
        res = bk.verify_file(f)
        assert not res.ok and res.errors, f.name
    assert bk.verify_file(live).ok


# ---------------------------------------------------------------- restauração
def test_valid_restore_with_automatic_backup_before(live, tmp_path):
    dest = tmp_path / "bk"
    snap = bk.create_backup(url(live), dest)
    expected = dump(live)
    populate(live, extra_title="Criada depois do backup")
    changed = dump(live)
    r = bk.restore_backup(snap.path, url(live), dest, "RESTAURAR")
    assert dump(live) == expected and integrity(live) and revision(live) == REAL_HEAD
    assert r.safety_backup.label == "pre-restauracao" and r.safety_backup.check.ok
    assert dump(r.safety_backup.path) == changed, "o estado anterior fica salvo"
    assert bk.verify_file(snap.path).ok


def test_restore_source_is_not_modified(live, tmp_path):
    snap = bk.create_backup(url(live), tmp_path / "bk")
    h = sha(snap.path)
    bk.restore_backup(snap.path, url(live), tmp_path / "bk", "RESTAURAR")
    assert sha(snap.path) == h


@pytest.mark.parametrize("word", ["", "restaurar", "SIM", None])
def test_restore_requires_explicit_confirmation(live, tmp_path, word):
    snap = bk.create_backup(url(live), tmp_path / "bk")
    populate(live, extra_title="nova")
    before = dump(live)
    with pytest.raises(bk.RestoreError, match="RESTAURAR"):
        bk.restore_backup(snap.path, url(live), tmp_path / "bk", word)
    assert dump(live) == before and len(bk.list_backups(tmp_path / "bk")) == 1


def test_invalid_backup_is_never_restored(live, tmp_path):
    before, h = dump(live), sha(live)
    bad = _corrupt(live, tmp_path / "ruim.db")
    for f in (bad, FIX / "trends.xml"):
        with pytest.raises(bk.RestoreError, match="inválido"):
            bk.restore_backup(f, url(live), tmp_path / "bk", "RESTAURAR")
    assert sha(live) == h and dump(live) == before
    assert not (tmp_path / "bk").exists(), "nenhum backup de segurança é necessário se nada muda"


def test_restore_refuses_live_file_itself(live, tmp_path):
    with pytest.raises(bk.RestoreError):
        bk.restore_backup(live, url(live), tmp_path / "bk", "RESTAURAR")


def test_restore_rolls_back_when_result_fails_verification(live, tmp_path, monkeypatch):
    snap = bk.create_backup(url(live), tmp_path / "bk")
    populate(live, extra_title="estado atual")
    before = dump(live)
    real = bk.verify_file

    def fake(path, full=True):
        res = real(path, full)
        if Path(path).resolve() == live.resolve() and dump(live) != before:
            res.ok, res.errors = False, ["simulado"]
        return res
    monkeypatch.setattr(bk, "verify_file", fake)
    with pytest.raises(bk.RestoreError, match="reposto"):
        bk.restore_backup(snap.path, url(live), tmp_path / "bk", "RESTAURAR")
    assert dump(live) == before and integrity(live)


def test_resolve_backup_blocks_paths_outside_folder(tmp_path):
    (tmp_path / "bk").mkdir()
    for name in ("../dml.db", "/etc/passwd", "x.txt", "", "nao_existe.db"):
        with pytest.raises(bk.RestoreError):
            bk.resolve_backup(tmp_path / "bk", name)


# ---------------------------------------------------------------- interface web
def test_database_page_backup_and_restore_flow(client, app, settings):
    r = client.get("/database")
    assert r.status_code == 200 and "Atualizado" in r.text and "Nenhum backup" in r.text
    assert "test.db" in r.text  # caminho do arquivo do banco (não o caminho da URL)
    r = client.post("/database/backup", data={"rotulo": "tela"})
    assert r.status_code == 303 and "ok=" in r.headers["location"]
    [b] = bk.list_backups(settings.backup_dir)
    page = client.get("/database").text
    assert b.name in page and "válido" in page and "Restaurar" in page

    client.post("/pautas/new", data={"channel_id": "1", "title": "Pauta criada depois", "format": "short_narrado"})
    assert "Pauta criada depois" in client.get("/pautas").text

    confirm = client.get(f"/database/restore?name={b.name}")
    assert confirm.status_code == 200 and "RESTAURAR" in confirm.text
    r = client.post("/database/restore", data={"name": b.name, "confirmacao": "sim", "entendo": "1"})
    assert "err=" in r.headers["location"]
    r = client.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR"})
    assert "err=" in r.headers["location"], "a caixa de confirmação também é exigida"
    assert "Pauta criada depois" in client.get("/pautas").text

    r = client.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"})
    assert r.status_code == 303 and "ok=" in r.headers["location"]
    assert "Pauta criada depois" not in client.get("/pautas").text  # app segue funcionando após restaurar
    names = [x.label for x in bk.list_backups(settings.backup_dir)]
    assert "pre-restauracao" in names


def test_database_page_marks_invalid_backup_and_blocks_restore(client, settings):
    settings.backup_dir.mkdir(parents=True)
    (settings.backup_dir / "dml-20260101-000000-000000-ruim.db").write_text("lixo", encoding="utf-8")
    page = client.get("/database").text
    assert "inválido" in page and "restore?name=dml-20260101" not in page
    r = client.post("/database/restore", data={"name": "dml-20260101-000000-000000-ruim.db",
                                               "confirmacao": "RESTAURAR", "entendo": "1"})
    assert "err=" in r.headers["location"]
    assert client.get("/database/restore?name=../test.db").status_code == 404


def test_backup_to_bad_destination_shows_error(client, tmp_path):
    blocker = tmp_path / "arquivo"
    blocker.write_text("x", encoding="utf-8")
    r = client.post("/database/backup", data={"destino": str(blocker / "sub")})
    assert r.status_code == 303 and "err=" in r.headers["location"]


# ---------------------------------------------------------------- linha de comando
def test_cli_commands(live, tmp_path, monkeypatch, capsys):
    s = Settings(database_url=url(live), backup_dir=tmp_path / "bk", log_dir=tmp_path / "logs")
    monkeypatch.setattr("app.dbtools.__main__.get_settings", lambda: s)
    assert cli(["status"]) == 0 and "Atualizado" in capsys.readouterr().out
    assert cli(["migrar"]) == 0 and "já está atualizado" in capsys.readouterr().out
    assert cli(["backup", "--rotulo", "cli"]) == 0
    [b] = bk.list_backups(s.backup_dir)
    assert cli(["backups"]) == 0 and b.name in capsys.readouterr().out
    assert cli(["verificar", str(b.path)]) == 0
    assert cli(["verificar", str(FIX / "news.xml")]) == 1
    monkeypatch.setattr("builtins.input", lambda _: "nao")
    assert cli(["restaurar", str(b.path)]) == 2
    assert cli(["restaurar", str(b.path), "--confirmar", "RESTAURAR"]) == 0
    assert "Restaurado com sucesso" in capsys.readouterr().out
