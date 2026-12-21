"""Etapa 3.2: contas de usuário (hash scrypt, validação, criação pelo terminal, migração 0002).

Todos os testes usam bancos temporários (tmp_path). Nenhum toca data/dml.db.
"""
import base64
import hashlib
import logging
import shutil
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import models
from app.auth import __main__ as auth_cli
from app.auth import passwords as pw
from app.auth.accounts import create_user
from app.auth.passwords import AccountError
from app.config import Settings
from app.db import Base
from app.dbtools import migrations as mig
from app.dbtools.sqlite_util import schema_signature
from app.main import create_app
from app.models import User
from app.seed import seed_channels

# Senha de teste propositalmente única, para procurá-la em banco, logs e saídas.
SENHA = "Cavalo-Bateria-Grampo-çã-42"


# ---------------------------------------------------------------- utilitários
def url(p: Path) -> str:
    return f"sqlite:///{p}"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def dump(p: Path) -> dict[str, list[tuple]]:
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
    finally:
        c.close()


def query(p: Path, sql: str) -> list[tuple]:
    c = sqlite3.connect(p)  # sempre fechada: no Windows uma conexão aberta prende o arquivo
    try:
        return c.execute(sql).fetchall()
    finally:
        c.close()


def signature(p: Path) -> dict:
    c = sqlite3.connect(p)
    try:
        return schema_signature(c)
    finally:
        c.close()


def make_rev_0001(p: Path) -> Path:
    """Banco v0.2 parado na revisão 0001 (antes das contas), com registros relacionados."""
    mig._run(url(p), lambda cfg: command.upgrade(cfg, "0001"))
    engine = create_engine(url(p))
    with Session(engine) as s:
        seed_channels(s)
        ch = s.query(models.Channel).first()
        pauta = models.Pauta(channel_id=ch.id, title="Pauta antiga", angle="ângulo", key_facts="fato 1")
        s.add(pauta)
        s.flush()
        s.add(models.Hook(pauta_id=pauta.id, text="Gancho com acentuação"))
        script = models.Script(pauta_id=pauta.id, duration_preset="short_60", title="Roteiro")
        s.add(script)
        s.flush()
        s.add(models.Scene(script_id=script.id, position=1, beat="gancho", narration="Cena 1"))
        s.commit()
    engine.dispose()
    return p


@pytest.fixture
def ready_db(tmp_path):
    """Banco novo já na revisão mais recente."""
    p = tmp_path / "contas.db"
    mig.prepare_database(url(p), tmp_path / "bk")
    return p


@pytest.fixture
def session(ready_db):
    engine = create_engine(url(ready_db))
    s = Session(engine)
    yield s
    s.close()
    engine.dispose()


# ---------------------------------------------------------------- hash e verificação
def test_hash_accepts_right_password_and_rejects_wrong():
    h = pw.hash_password(SENHA)
    assert pw.verify_password(SENHA, h)
    assert not pw.verify_password(SENHA + "x", h)
    assert not pw.verify_password(SENHA.upper(), h)
    assert not pw.verify_password("", h)


def test_salt_makes_hashes_differ():
    a, b = pw.hash_password(SENHA), pw.hash_password(SENHA)
    assert a != b
    assert pw.verify_password(SENHA, a) and pw.verify_password(SENHA, b)


def test_hash_format_is_self_describing():
    h = pw.hash_password(SENHA)
    alg, params, salt, dk = h.split("$")
    assert alg == "scrypt" and params == "n=32768,r=8,p=1"
    assert len(base64.b64decode(salt, validate=True)) == 16
    assert len(base64.b64decode(dk, validate=True)) == 32
    assert SENHA not in h


def test_hash_with_other_parameters_still_verifies():
    """O formato guarda os parâmetros: um hash antigo com outro custo continua válido."""
    salt = b"0123456789abcdef"
    dk = hashlib.scrypt(SENHA.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    h = f"scrypt$n=16384,r=8,p=1${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"
    assert pw.verify_password(SENHA, h)


@pytest.mark.parametrize("stored", [
    None, "", "texto qualquer", "scrypt$", "bcrypt$n=32768,r=8,p=1$AAAA$AAAA",
    "scrypt$n=32768,r=8,p=1$não-base64$AAAA",
    "scrypt$n=32768,r=8,p=1$AAAAAAAAAAAAAAAAAAAAAA==$curto==",
    "scrypt$n=1000,r=8,p=1$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",  # n não é potência de 2
    "scrypt$n=1073741824,r=8,p=1$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",  # custo absurdo
    "scrypt$n=1048576,r=32,p=16$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",  # memória demais
    "scrypt$n=" + "9" * 5000 + ",r=8,p=1$AAAA$AAAA",  # número gigante (int() falharia)
    "scrypt$n=٣٢٧٦٨,r=8,p=1$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",  # dígitos não ASCII
    12345, b"scrypt$n=32768,r=8,p=1$AAAA$AAAA",
])
def test_malformed_hash_is_rejected_without_exception(stored):
    assert pw.verify_password(SENHA, stored) is False


def test_tampered_hash_is_rejected():
    alg, params, salt, dk = pw.hash_password(SENHA).split("$")
    raw = bytearray(base64.b64decode(dk))
    raw[0] ^= 1
    assert not pw.verify_password(SENHA, "$".join([alg, params, salt, base64.b64encode(bytes(raw)).decode()]))


def test_overlong_or_non_string_password_is_rejected_without_exception():
    h = pw.hash_password(SENHA)
    assert pw.verify_password("a" * 257, h) is False
    assert pw.verify_password(None, h) is False
    with pytest.raises(AccountError):
        pw.hash_password("")


def test_dummy_verification_for_missing_user_has_the_same_cost(monkeypatch):
    """Usuário inexistente: roda um scrypt com os MESMOS parâmetros e retorna False."""
    h = pw.hash_password(SENHA)
    pw._dummy_hash()  # gerado uma vez por processo (cache); não entra na contagem
    calls = []
    real = pw._scrypt
    monkeypatch.setattr(pw, "_scrypt", lambda *a: calls.append(a[2:]) or real(*a))
    assert pw.verify_password_or_dummy(SENHA, None) is False
    assert pw.verify_password_or_dummy("", None) is False
    assert pw.verify_password_or_dummy(SENHA, h) is True
    assert pw.verify_password_or_dummy("errada-errada", h) is False
    expected = (pw.SCRYPT_N, pw.SCRYPT_R, pw.SCRYPT_P, pw.DKLEN)
    assert calls == [expected] * 4


# ---------------------------------------------------------------- validação
@pytest.mark.parametrize("raw, expected", [
    ("Admin", "admin"), ("  GUSTAVO.Melo ", "gustavo.melo"), ("a_b-c.9", "a_b-c.9"), ("abc", "abc"), ("x" * 32, "x" * 32),
])
def test_username_is_normalized_to_lowercase(raw, expected):
    assert pw.normalize_username(raw) == expected


@pytest.mark.parametrize("raw", ["", "ab", "x" * 33, "com espaço", "joão", "ad$min", "a/b", "user@mail", None, "ＡＢＣ"])
def test_invalid_usernames_are_refused(raw):
    with pytest.raises(AccountError, match="Nome de usuário inválido"):
        pw.normalize_username(raw)


def test_password_limits_and_equal_to_username():
    with pytest.raises(AccountError, match="pelo menos 12"):
        pw.validate_password("a" * 11, "admin")
    with pytest.raises(AccountError, match="no máximo 256"):
        pw.validate_password("a" * 257, "admin")
    with pytest.raises(AccountError, match="igual ao nome"):
        pw.validate_password("Administrador", "administrador")
    pw.validate_password("a" * 12, "admin")
    pw.validate_password("a" * 256, "admin")
    pw.validate_password("só letras minúsculas", "admin")  # sem regras de composição


def test_validation_messages_never_reveal_password_or_hash_parameters():
    for pwd in ["curta", "x" * 300, "administrador"]:
        with pytest.raises(AccountError) as e:
            pw.validate_password(pwd, "administrador")
        msg = str(e.value)
        assert pwd not in msg and "scrypt" not in msg and "n=" not in msg


# ---------------------------------------------------------------- criação (função)
def test_create_user_stores_only_the_hash(session, ready_db):
    u = create_user(session, "  Admin ", SENHA)
    assert u.username == "admin" and u.is_active and u.last_login_at is None
    assert u.created_at is not None and u.updated_at is not None
    assert u.password_hash.startswith("scrypt$n=32768,r=8,p=1$")
    assert pw.verify_password(SENHA, u.password_hash)
    assert "hash" not in repr(u) and u.password_hash not in repr(u)
    session.close()
    assert SENHA.encode("utf-8") not in ready_db.read_bytes()


def test_second_user_and_duplicate_are_refused(session):
    create_user(session, "admin", SENHA)
    with pytest.raises(AccountError, match="já existe"):
        create_user(session, "ADMIN", "outra-senha-longa")
    with pytest.raises(AccountError, match="apenas um usuário"):
        create_user(session, "outro", "outra-senha-longa")
    assert session.scalars(select(User.username)).all() == ["admin"]


def test_invalid_input_creates_nothing(session):
    for name, pwd in [("ab", SENHA), ("admin", "curta"), ("administrador", "Administrador")]:
        with pytest.raises(AccountError):
            create_user(session, name, pwd)
    assert session.scalars(select(User)).all() == []


# ---------------------------------------------------------------- criação (terminal)
class FakeStdin:
    def __init__(self, tty: bool):
        self.tty = tty

    def isatty(self):
        return self.tty

    def readline(self):  # nada pode ser lido do stdin real
        raise AssertionError("leitura inesperada do stdin")


@pytest.fixture
def cli(ready_db, tmp_path, monkeypatch):
    """Roda `python -m app.auth` contra o banco temporário, simulando o terminal e o getpass."""
    s = Settings(database_url=url(ready_db), log_dir=tmp_path / "logs", backup_dir=tmp_path / "bk")
    monkeypatch.setattr(auth_cli, "get_settings", lambda: s)

    def run(argv, senhas=(), tty=True, nome=None):
        monkeypatch.setattr("sys.stdin", FakeStdin(tty))
        answers = iter(senhas)
        prompts = []

        def fake_getpass(prompt=""):
            prompts.append(prompt)
            return next(answers)

        monkeypatch.setattr("getpass.getpass", fake_getpass)
        monkeypatch.setattr("builtins.input", lambda prompt="": nome)
        return auth_cli.main(argv), prompts

    return run


def users(p: Path) -> list[tuple]:
    return query(p, "SELECT username, is_active FROM users")


def test_cli_creates_admin(cli, ready_db, capsys, caplog):
    caplog.set_level(logging.DEBUG)
    code, prompts = cli(["criar-usuario", "--usuario", "Admin"], senhas=[SENHA, SENHA])
    out = capsys.readouterr()
    assert code == 0, out.err
    assert prompts == ["Senha: ", "Repita a senha: "]
    assert "Administrador 'admin' criado" in out.out
    # Etapa 3.4: a mensagem antiga dizia que o login web ainda não existia.
    assert "abra /login no navegador" in out.out and "ainda não existe" not in out.out
    assert users(ready_db) == [("admin", 1)]
    stored = query(ready_db, "SELECT password_hash FROM users")[0][0]
    # A senha e o hash não aparecem em lugar nenhum: saída, erros, logs e bytes do banco.
    for text in (out.out, out.err, caplog.text):
        assert SENHA not in text and stored not in text and "scrypt" not in text
    assert SENHA.encode("utf-8") not in ready_db.read_bytes()


def test_cli_asks_username_when_not_given(cli, ready_db, capsys):
    code, _ = cli(["criar-usuario"], senhas=[SENHA, SENHA], nome="  Operador ")
    assert code == 0, capsys.readouterr().err
    assert users(ready_db) == [("operador", 1)]


def test_cli_refuses_mismatched_passwords(cli, ready_db, capsys):
    code, _ = cli(["criar-usuario", "--usuario", "admin"], senhas=[SENHA, SENHA + "!"])
    out = capsys.readouterr()
    assert code == 1 and "não coincidem" in out.err
    assert SENHA not in out.out + out.err
    assert users(ready_db) == []


def test_cli_refuses_non_interactive_input(cli, ready_db, capsys):
    code, prompts = cli(["criar-usuario", "--usuario", "admin"], senhas=[SENHA, SENHA], tty=False)
    assert code == 2 and prompts == []  # nem chega a pedir a senha
    assert "terminal interativo" in capsys.readouterr().err
    assert users(ready_db) == []


def test_cli_refuses_second_user(cli, ready_db, capsys):
    assert cli(["criar-usuario", "--usuario", "admin"], senhas=[SENHA, SENHA])[0] == 0
    code, prompts = cli(["criar-usuario", "--usuario", "outro"], senhas=[SENHA, SENHA])
    assert code == 1 and prompts == []
    assert "apenas um usuário" in capsys.readouterr().err
    assert users(ready_db) == [("admin", 1)]


def test_cli_validation_error_is_clear_and_safe(cli, ready_db, capsys):
    code, _ = cli(["criar-usuario", "--usuario", "admin"], senhas=["curta", "curta"])
    err = capsys.readouterr().err
    assert code == 1 and "pelo menos 12" in err and "Nada foi criado" in err
    assert "curta" not in err.replace("pelo menos", "") and "Traceback" not in err
    code, _ = cli(["criar-usuario", "--usuario", "a b"], senhas=[SENHA, SENHA])
    assert code == 1 and "Nome de usuário inválido" in capsys.readouterr().err
    assert users(ready_db) == []


def test_cli_password_is_never_accepted_as_argument(cli, capsys):
    with pytest.raises(SystemExit) as e:
        cli(["criar-usuario", "--usuario", "admin", "--senha", SENHA])
    assert e.value.code == 2
    assert SENHA not in capsys.readouterr().out


def test_cli_refuses_database_with_pending_migration(tmp_path, monkeypatch, capsys):
    db = make_rev_0001(tmp_path / "antigo.db")
    h = sha(db)
    s = Settings(database_url=url(db), log_dir=tmp_path / "logs", backup_dir=tmp_path / "bk")
    monkeypatch.setattr(auth_cli, "get_settings", lambda: s)
    monkeypatch.setattr("sys.stdin", FakeStdin(True))
    monkeypatch.setattr("getpass.getpass", lambda prompt="": pytest.fail("não deveria pedir senha"))
    assert auth_cli.main(["criar-usuario", "--usuario", "admin"]) == 2
    assert "migrado" in capsys.readouterr().err
    assert sha(db) == h


# ---------------------------------------------------------------- migração 0002
def upgrade_to(db: Path, rev: str) -> None:
    mig._run(url(db), lambda cfg: command.upgrade(cfg, rev))


def test_0002_follows_0001_in_the_revision_chain():
    chain = [r.revision for r in mig.script_directory().walk_revisions("base", "heads")][::-1]
    assert chain[:2] == ["0001", "0002"] and chain[-1] == mig.head_revision()


def test_upgrade_from_0001_preserves_records_and_only_adds_users(tmp_path):
    db = make_rev_0001(tmp_path / "v02.db")
    before = dump(db)
    assert revision(db) == "0001" and sum(len(v) for v in before.values()) >= 6
    copy = tmp_path / "copia-0001.db"
    shutil.copyfile(db, copy)

    upgrade_to(db, "0002")

    assert revision(db) == "0002"
    after = dump(db)
    assert after.pop("users") == []
    assert after == before, "nenhum registro existente pode mudar"
    # Estrutura: as tabelas antigas ficam idênticas; só users é nova.
    sig_before, sig_after = signature(copy), signature(db)
    assert set(sig_after) - set(sig_before) == {"users"}
    assert {t: sig_after[t] for t in sig_before} == sig_before
    assert query(db, "PRAGMA integrity_check") == [("ok",)]


def test_final_schema_matches_models(tmp_path):
    db = make_rev_0001(tmp_path / "v02.db")
    mig.migrate(url(db), tmp_path / "bk")
    engine = create_engine(url(db))
    try:
        with engine.connect() as conn:
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
    finally:
        engine.dispose()


def test_downgrade_of_0002_is_blocked_and_changes_nothing(tmp_path):
    db = make_rev_0001(tmp_path / "v02.db")
    upgrade_to(db, "0002")
    before = dump(db)
    with pytest.raises(NotImplementedError, match="restauração de backup"):
        mig._run(url(db), lambda cfg: command.downgrade(cfg, "0001"))
    assert revision(db) == "0002" and dump(db) == before


def test_startup_refuses_pending_0002_without_touching_database(tmp_path):
    db = make_rev_0001(tmp_path / "v02.db")
    h = sha(db)
    with pytest.raises(mig.DatabaseNotReady, match=r"0002 \(não destrutiva\).*migrar"):
        mig.prepare_database(url(db), tmp_path / "bk")
    s = Settings(database_url=url(db), log_dir=tmp_path / "logs", backup_dir=tmp_path / "bk", request_delay=0)
    with pytest.raises(mig.DatabaseNotReady):
        create_app(s)
    assert sha(db) == h and revision(db) == "0001"
    assert not (tmp_path / "bk").exists(), "a inicialização não faz backup nem migra"


def test_database_page_shows_updated_at_head_on_new_database(client):
    r = client.get("/database")
    assert r.status_code == 200
    assert "Atualizado" in r.text and mig.head_revision() in r.text
