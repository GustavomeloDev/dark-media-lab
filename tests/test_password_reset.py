"""Etapa 3.5: redefinição de senha pelo terminal e as correções de login ligadas a ela.

Tudo roda em bancos temporários. As senhas são geradas a cada execução.
"""
import getpass
import logging
import secrets
import sqlite3
import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from alembic import command
from sqlalchemy import select
from sqlalchemy.exc import DatabaseError

from app.auth import __main__ as auth_cli
from app.auth import login as login_mod
from app.auth import passwords as pw
from app.auth.accounts import only_account, reset_password
from app.auth.passwords import AccountError
from app.auth.sessions import COOKIE_NAME
from app.config import Settings
from app.dbtools import backup as bk
from app.dbtools import migrations as mig
from app.dbtools.__main__ import main as dbtools_cli
from app.models import LoginAttempt, User, UserSession

from .conftest import TEST_USER, add_user, make_client, open_session
from .test_database import dump, make_legacy, sha, url


# ---------------------------------------------------------------- utilitários
@pytest.fixture(scope="session")
def new_password() -> str:
    return secrets.token_urlsafe(18)


@pytest.fixture(scope="session")
def new_password_hash(new_password) -> str:
    return pw.hash_password(new_password)


@pytest.fixture
def db_file(settings) -> Path:
    return Path(settings.database_url.removeprefix("sqlite:///"))


@pytest.fixture
def user(app, test_password_hash) -> int:
    return add_user(app, test_password_hash)


def execute(db: Path, *statements, timeout: float = 5) -> None:
    """Grava por uma conexão independente, como faria outro processo."""
    c = sqlite3.connect(db, timeout=timeout)
    try:
        for sql, params in statements:
            c.execute(sql, params)
        c.commit()
    finally:
        c.close()


def web_login(app, password, username=TEST_USER):
    c = make_client(app)
    return c, c.post("/login", data={"username": username, "password": password})


def rows(app, model):
    with app.state.db.SessionLocal() as s:
        return s.scalars(select(model)).all()


# ---------------------------------------------------------------- corrida entre login e troca de senha
@pytest.mark.parametrize("change", ["senha", "inativa", "removida"])
def test_account_changed_while_password_is_being_checked_opens_no_session(
        app, user, db_file, test_password, new_password_hash, monkeypatch, change):
    """O login lê o hash, gasta tempo no scrypt e só então grava a sessão. Se nesse intervalo
    outro processo trocar a senha (ou desativar a conta), a senha antiga não pode entrar."""
    statement = {"senha": ("UPDATE users SET password_hash = ?", (new_password_hash,)),
                 "inativa": ("UPDATE users SET is_active = 0", ()),
                 "removida": ("DELETE FROM users", ())}[change]
    original = login_mod.verify_password_or_dummy
    checked = []

    def verify_then_change(password, stored):
        ok = original(password, stored)
        checked.append(ok)
        execute(db_file, statement)
        return ok

    monkeypatch.setattr(login_mod, "verify_password_or_dummy", verify_then_change)
    c, r = web_login(app, test_password)
    assert checked == [True], "a senha antiga conferia no momento da verificação"
    assert r.status_code == 401 and login_mod.FAILED in r.text
    assert COOKIE_NAME not in c.cookies and rows(app, UserSession) == []
    assert [a.succeeded for a in rows(app, LoginAttempt)] == [False]


def test_login_holds_the_write_lock_from_the_recheck_to_the_commit(app, user, db_file, test_password,
                                                                   new_password_hash, monkeypatch):
    """Depois da releitura ninguém consegue trocar a senha antes de a sessão ser gravada."""
    original = login_mod.create_session
    refused = []

    def create_while_other_process_tries(*args):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            execute(db_file, ("UPDATE users SET password_hash = ?", (new_password_hash,)), timeout=0)
        refused.append(True)
        return original(*args)

    monkeypatch.setattr(login_mod, "create_session", create_while_other_process_tries)
    c, r = web_login(app, test_password)
    assert refused == [True] and r.status_code == 303 and COOKIE_NAME in c.cookies


# ---------------------------------------------------------------- terminal simulado
class FakeStdin:
    def __init__(self, tty: bool = True):
        self.tty = tty

    def isatty(self):
        return self.tty

    def readline(self):  # nada pode ser lido do stdin real
        raise AssertionError("leitura inesperada do stdin")


@pytest.fixture
def cli(app, settings, monkeypatch):
    """Roda `python -m app.auth` no banco temporário do `app`, com o servidor "ligado".
    Cada resposta pode ser um texto ou uma exceção (ex.: KeyboardInterrupt) a lançar."""
    monkeypatch.setattr(auth_cli, "get_settings", lambda: settings)

    def run(argv, senhas=(), respostas=(), tty=True):
        prompts = []

        def reader(values):
            it = iter(values)

            def read(prompt=""):
                prompts.append(prompt)
                value = next(it)
                if isinstance(value, type) and issubclass(value, BaseException):
                    raise value
                return value
            return read

        monkeypatch.setattr(sys, "stdin", FakeStdin(tty))
        monkeypatch.setattr("getpass.getpass", reader(senhas))
        monkeypatch.setattr("builtins.input", reader(respostas))
        return auth_cli.main(argv), prompts

    return run


CREATE = ["criar-usuario", "--usuario", TEST_USER]
SPACES = [("  ", ""), ("", "  "), (" ", " "), ("\u00a0", "\u3000")]  # inclui espaços que strip() também removeria


# ---------------------------------------------------------------- senha exatamente como digitada
@pytest.mark.parametrize("before,after", SPACES)
def test_password_with_outer_spaces_created_in_the_terminal_logs_in_on_the_web(app, cli, new_password, before, after):
    password = before + new_password + after
    assert cli(CREATE, senhas=[password, password])[0] == 0
    assert web_login(app, new_password)[1].status_code == 401, "sem os espaços é outra senha"
    c, r = web_login(app, password)
    assert r.status_code == 303 and COOKIE_NAME in c.cookies


def test_login_still_trims_the_username_and_not_the_password(app, user, test_password):
    assert web_login(app, test_password, username=f"  {TEST_USER.upper()} ")[1].status_code == 303
    assert web_login(app, f" {test_password}")[1].status_code == 401
    assert web_login(app, f"{test_password} ")[1].status_code == 401


# ---------------------------------------------------------------- caracteres de controle
CONTROL = ["\x16", "\x00", "\t", "\r", "\x1b", "\x7f", "\x85"]


@pytest.mark.parametrize("char", CONTROL + ["\ud83d"])
def test_control_characters_are_refused_when_creating(cli, app, new_password, capsys, char):
    password = new_password[:8] + char + new_password[8:]
    code, _ = cli(CREATE, senhas=[password, password])
    out = capsys.readouterr()
    assert code == 1 and "caractere de controle" in out.err and "digite a senha" in out.err
    assert "Nada foi criado" in out.err and "Traceback" not in out.err
    for part in (password, new_password[:8], new_password[8:], repr(char)):
        assert part not in out.out + out.err
    assert rows(app, User) == []


def test_failed_paste_gets_the_paste_hint_and_not_the_length_message(cli, capsys):
    """No Windows, Ctrl+V em alguns terminais chega como um único caractere \\x16."""
    assert cli(CREATE, senhas=["\x16", "\x16"])[0] == 1
    err = capsys.readouterr().err
    assert "colagem" in err and "pelo menos 12" not in err


def test_existing_account_with_control_character_can_still_log_in(app, new_password):
    """O login não passa pela regra nova: contas antigas não podem ficar trancadas."""
    password = new_password + "\x16"
    add_user(app, pw.hash_password(password))
    assert web_login(app, password)[1].status_code == 303


def test_ordinary_unicode_and_inner_spaces_are_accepted():
    pw.validate_password("frase com espaços, çã e 🔑", TEST_USER)


# ---------------------------------------------------------------- transação da redefinição
def reset(app, account, new_hash):
    with app.state.db.SessionLocal() as s:
        reset_password(s, account, new_hash, app.state.clock())


def account_of(app):
    with app.state.db.SessionLocal() as s:
        return only_account(s)


@pytest.fixture
def busy_account(app, user):
    """Conta com duas sessões ativas e bloqueada por falhas; outro nome também bloqueado."""
    tokens = [open_session(app), open_session(app)]
    now = app.state.clock()
    with app.state.db.SessionLocal() as s:
        for name in (TEST_USER, "outro"):
            s.add_all(LoginAttempt(username=name, attempted_at=now - timedelta(seconds=i), succeeded=False)
                      for i in range(5))
        s.commit()
    return tokens


def test_reset_changes_hash_ends_sessions_and_clears_only_this_lock(app, busy_account, test_password, new_password,
                                                                    new_password_hash):
    assert web_login(app, test_password)[1].status_code == 429
    reset(app, account_of(app), new_password_hash)
    for token in busy_account:
        r = make_client(app, token).get("/")
        assert r.status_code == 303 and r.headers["location"].startswith("/login")
    assert web_login(app, test_password)[1].status_code == 401
    assert web_login(app, new_password)[1].status_code == 303
    assert web_login(app, new_password, username="outro")[1].status_code == 429, "outros nomes seguem bloqueados"


TRIGGERS = {
    "sessoes": "CREATE TRIGGER falha BEFORE UPDATE ON sessions BEGIN SELECT RAISE(ABORT, 'falha simulada'); END",
    "tentativas": "CREATE TRIGGER falha BEFORE DELETE ON login_attempts BEGIN SELECT RAISE(ABORT, 'falha simulada'); END",
}


@pytest.mark.parametrize("step", TRIGGERS)
def test_failure_in_the_middle_of_the_write_changes_nothing(app, busy_account, db_file, new_password_hash, step):
    """O erro vem do próprio SQLite, depois de o hash novo já ter sido escrito na transação."""
    account, before = account_of(app), dump(db_file)
    execute(db_file, (TRIGGERS[step], ()))
    with pytest.raises(DatabaseError, match="falha simulada") as e:
        reset(app, account, new_password_hash)
    assert new_password_hash not in str(e.value) and account.password_hash not in str(e.value)
    assert dump(db_file) == before
    execute(db_file, ("DROP TRIGGER falha", ()))
    reset(app, account, new_password_hash)  # sem a falha, o mesmo pedido funciona


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_failure_or_interruption_at_the_commit_changes_nothing(app, busy_account, db_file, new_password_hash, error):
    account, before = account_of(app), dump(db_file)
    with app.state.db.SessionLocal() as s:
        def fail():
            raise error
        s.commit = fail
        with pytest.raises(error):
            reset_password(s, account, new_password_hash, app.state.clock())
        # A trava já foi solta, com a sessão ainda aberta.
        execute(db_file, ("UPDATE users SET is_active = is_active", ()), timeout=0)
    assert dump(db_file) == before


@pytest.mark.parametrize("sql", ["UPDATE users SET password_hash = 'outro'", "UPDATE users SET is_active = 0",
                                 "DELETE FROM users"])
def test_reset_is_refused_if_the_account_changed_meanwhile(app, busy_account, db_file, new_password_hash, sql):
    account = account_of(app)
    execute(db_file, (sql, ()))
    before = dump(db_file)
    with pytest.raises(AccountError, match="mudou enquanto a senha era digitada"):
        reset(app, account, new_password_hash)
    assert dump(db_file) == before


def test_account_repr_never_shows_the_hash(app, user, test_password_hash):
    assert test_password_hash not in repr(account_of(app))


# ---------------------------------------------------------------- comando redefinir-senha
RESET = ["redefinir-senha"]


def test_command_changes_the_password_with_the_server_running(app, cli, busy_account, test_password, new_password,
                                                              capsys):
    assert web_login(app, test_password)[1].status_code == 429, "conta bloqueada antes"
    code, prompts = cli(RESET, senhas=[new_password, new_password], respostas=["REDEFINIR"])
    out = capsys.readouterr()
    assert code == 0, out.err
    assert prompts == ["Nova senha: ", "Repita a nova senha: ", "Digite REDEFINIR para confirmar: "]
    assert f"Conta: {TEST_USER}" in out.out and "redefinida" in out.out
    assert "Backups antigos guardam a senha antiga" in out.out
    for token in busy_account:
        r = make_client(app, token).get("/pautas")
        assert r.status_code == 303 and r.headers["location"] == "/login?next=%2Fpautas&aviso=sessao"
    assert web_login(app, test_password)[1].status_code == 401
    assert web_login(app, new_password)[1].status_code == 303


@pytest.mark.parametrize("before,after", SPACES)
def test_password_with_outer_spaces_reset_in_the_terminal_logs_in_on_the_web(app, user, cli, new_password,
                                                                            before, after):
    password = before + new_password + after
    assert cli(RESET, senhas=[password, password], respostas=["REDEFINIR"])[0] == 0
    assert web_login(app, new_password)[1].status_code == 401, "sem os espaços é outra senha"
    assert web_login(app, password)[1].status_code == 303


@pytest.mark.parametrize("answers", [
    {"respostas": [""]}, {"respostas": ["redefinir"]}, {"respostas": ["s"]},
    {"respostas": [KeyboardInterrupt]}, {"respostas": [EOFError]},
    {"senhas": [KeyboardInterrupt]}, {"senhas": ["x" * 12, EOFError]}])
def test_cancelling_changes_nothing(cli, busy_account, db_file, new_password, capsys, answers):
    before = dump(db_file)
    code, _ = cli(RESET, **{"senhas": [new_password, new_password], **answers})
    assert code == 1 and "Nada foi alterado" in capsys.readouterr().err
    assert dump(db_file) == before


@pytest.mark.parametrize("first,second,message", [
    ("a" * 12, "a" * 13, "não coincidem"), ("curta", "curta", "pelo menos 12"), ("a" * 257, "a" * 257, "no máximo 256"),
    ("abc\x16" * 4, "abc\x16" * 4, "digite a senha em vez de colar")])
def test_invalid_passwords_change_nothing_and_are_not_shown(cli, user, db_file, capsys, first, second, message):
    before = dump(db_file)
    code, prompts = cli(RESET, senhas=[first, second])
    out = capsys.readouterr()
    assert code == 1 and message in out.err and "Nada foi alterado" in out.err
    assert len(prompts) == 2, "nem pede a confirmação"
    assert first not in out.out + out.err and "\x16" not in out.out + out.err
    assert dump(db_file) == before


def test_password_equal_to_username_is_refused(app, cli, test_password_hash, capsys):
    add_user(app, test_password_hash, username="administrador")
    assert cli(RESET, senhas=["Administrador"] * 2)[0] == 1
    assert "igual ao nome de usuário" in capsys.readouterr().err


@pytest.mark.parametrize("case,message", [("nenhum", "criar-usuario"), ("inativo", "inativa"), ("dois", "mais de um")])
def test_unexpected_accounts_are_refused_before_asking_the_password(app, cli, db_file, test_password_hash, capsys,
                                                                    case, message):
    if case != "nenhum":
        add_user(app, test_password_hash, active=case != "inativo")
    if case == "dois":
        add_user(app, test_password_hash, username="segundo")
    before = dump(db_file)
    code, prompts = cli(RESET)
    err = capsys.readouterr().err
    assert code == 1 and prompts == [] and message in err and "Nada foi alterado" in err
    assert dump(db_file) == before


def test_non_interactive_input_is_refused(cli, user, db_file, capsys):
    before = dump(db_file)
    code, prompts = cli(RESET, tty=False)
    assert code == 2 and prompts == [] and "terminal interativo" in capsys.readouterr().err
    assert dump(db_file) == before


@pytest.mark.parametrize("kind,message", [("pendente", "app.dbtools migrar"), ("legado", "app.dbtools migrar"),
                                          ("vazio", "ainda não existe")])
def test_database_not_ready_is_refused_and_untouched(tmp_path, monkeypatch, capsys, kind, message):
    db = tmp_path / "antigo.db"
    if kind == "pendente":
        mig._run(url(db), lambda cfg: command.upgrade(cfg, "0002"))
    elif kind == "legado":
        make_legacy(db)
    before = sha(db) if db.exists() else None
    s = Settings(database_url=url(db), log_dir=tmp_path / "logs", backup_dir=tmp_path / "bk")
    monkeypatch.setattr(auth_cli, "get_settings", lambda: s)
    monkeypatch.setattr(sys, "stdin", FakeStdin())
    monkeypatch.setattr("getpass.getpass", lambda prompt="": pytest.fail("não deveria pedir senha"))
    assert auth_cli.main(RESET) == 2 and message in capsys.readouterr().err
    assert (sha(db) if db.exists() else None) == before


def test_busy_database_gives_a_clear_message_and_changes_nothing(app, user, cli, db_file, new_password, capsys,
                                                                 monkeypatch):
    before = dump(db_file)
    original = auth_cli.reset_password

    def without_waiting(s, *args):  # não espera os 5 s do driver
        s.connection().exec_driver_sql("PRAGMA busy_timeout = 0")
        return original(s, *args)

    monkeypatch.setattr(auth_cli, "reset_password", without_waiting)
    other = sqlite3.connect(db_file)
    try:
        other.execute("BEGIN IMMEDIATE")
        code, _ = cli(RESET, senhas=[new_password] * 2, respostas=["REDEFINIR"])
    finally:
        other.close()
    err = capsys.readouterr().err
    assert code == 1 and "ocupado" in err and "Nada foi alterado" in err
    assert "locked" not in err and "Traceback" not in err and "UPDATE" not in err
    assert dump(db_file) == before


@pytest.mark.parametrize("when,code,message", [("antes", 1, "Nada foi alterado"), ("depois", 0, "redefinida")])
def test_interruption_while_writing_reports_what_really_happened(app, user, cli, test_password, new_password, capsys,
                                                                 monkeypatch, when, code, message):
    original = auth_cli.reset_password

    def interrupted(*args):
        if when == "depois":
            original(*args)
        raise KeyboardInterrupt

    monkeypatch.setattr(auth_cli, "reset_password", interrupted)
    assert cli(RESET, senhas=[new_password] * 2, respostas=["REDEFINIR"])[0] == code
    out = capsys.readouterr()
    assert message in out.out + out.err
    assert web_login(app, new_password if when == "depois" else test_password)[1].status_code == 303


def test_write_error_is_reported_without_details(app, busy_account, cli, db_file, new_password, capsys):
    before = dump(db_file)
    execute(db_file, (TRIGGERS["tentativas"], ()))
    assert cli(RESET, senhas=[new_password] * 2, respostas=["REDEFINIR"])[0] == 1
    err = capsys.readouterr().err
    assert "Nada foi alterado" in err and "falha simulada" not in err and "Traceback" not in err
    assert dump(db_file) == before


@pytest.mark.parametrize("argv", [["redefinir-senha", "--senha", "{pw}"], ["redefinir-senha", "{pw}"],
                                  ["redefinir-senha", "--senha={pw}"], ["criar-usuario", "--senha", "{pw}"], ["{pw}"]])
def test_password_as_argument_is_refused_and_never_echoed(cli, new_password, capsys, argv):
    with pytest.raises(SystemExit) as e:
        cli([a.format(pw=new_password) for a in argv])
    out = capsys.readouterr()
    assert e.value.code == 2 and "nunca é aceita como argumento" in out.err
    assert new_password not in out.out + out.err


@pytest.mark.parametrize("argv", [CREATE, RESET])
def test_terminal_that_cannot_hide_typing_is_refused(app, cli, test_password_hash, monkeypatch, capsys, argv):
    if argv == RESET:
        add_user(app, test_password_hash)
    monkeypatch.setattr(sys, "stdin", FakeStdin())
    # O getpass real, no caminho em que ele só avisaria e mostraria a senha digitada.
    monkeypatch.setattr("getpass.getpass", getpass.fallback_getpass)
    assert auth_cli.main(argv) == 1
    assert "não consegue esconder" in capsys.readouterr().err


def test_no_secret_in_output_logs_or_database_bytes(app, user, cli, settings, db_file, test_password, new_password,
                                                    test_password_hash, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    web_login(app, test_password)
    assert cli(RESET, senhas=[new_password] * 2, respostas=["REDEFINIR"])[0] == 0
    web_login(app, new_password)
    out = capsys.readouterr()
    stored = rows(app, User)[0].password_hash
    assert stored != test_password_hash
    files = "".join(p.read_text(encoding="utf-8") for p in Path(settings.log_dir).glob("*.log*"))
    for text in (out.out, out.err, caplog.text, files):
        for secret in (test_password, new_password, test_password_hash, stored, "scrypt$"):
            assert secret not in text
    assert "senha redefinida" in caplog.text
    assert new_password.encode() not in db_file.read_bytes()


def test_help_lists_the_command(cli, capsys):
    with pytest.raises(SystemExit) as e:
        cli(["--help"])
    assert e.value.code == 0 and "redefinir-senha" in capsys.readouterr().out


# ---------------------------------------------------------------- restauração de backup
BEFORE = "A senha de login voltará a ser a que valia quando este backup foi feito"
AFTER = "A senha de login agora é a que valia quando o backup foi feito"


def reset_ok(cli, password):
    assert cli(RESET, senhas=[password] * 2, respostas=["REDEFINIR"])[0] == 0


def test_web_restore_warns_and_brings_the_old_password_back(app, user, cli, settings, test_password, new_password):
    b = bk.create_backup(settings.database_url, settings.backup_dir, label="senha-antiga")
    reset_ok(cli, new_password)
    c, _ = web_login(app, new_password)
    page = c.get("/database/restore", params={"name": b.name}).text
    assert BEFORE in page and "redefinir-senha" in page
    r = c.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"})
    assert AFTER in parse_qs(urlsplit(r.headers["location"]).query)["ok"][0]
    # A sessão era posterior ao backup: quem restaurou cai no login, onde o texto fixo explica a senha.
    r = c.get("/database")
    assert r.status_code == 303 and "Depois de restaurar um backup, vale a senha" in c.get(r.headers["location"]).text
    assert web_login(app, new_password)[1].status_code == 401
    assert web_login(app, test_password)[1].status_code == 303
    reset_ok(cli, new_password)  # uma nova redefinição resolve
    assert web_login(app, new_password)[1].status_code == 303
    assert web_login(app, test_password)[1].status_code == 401


def test_cli_restore_warns_before_confirming_and_after(app, user, settings, monkeypatch, capsys):
    b = bk.create_backup(settings.database_url, settings.backup_dir, label="cli")
    monkeypatch.setattr("app.dbtools.__main__.get_settings", lambda: settings)
    app.state.db.engine.dispose()
    assert dbtools_cli(["restaurar", str(b.path), "--confirmar", "não"]) != 0
    out = capsys.readouterr().out
    assert BEFORE in out and AFTER not in out
    assert dbtools_cli(["restaurar", str(b.path), "--confirmar", "RESTAURAR"]) == 0
    assert AFTER in capsys.readouterr().out


def test_backup_without_account_points_to_criar_usuario(app, settings, test_password_hash):
    b = bk.create_backup(settings.database_url, settings.backup_dir, label="sem-conta")
    add_user(app, test_password_hash)
    c = make_client(app, open_session(app))
    page = c.get("/database/restore", params={"name": b.name}).text
    assert "não tem conta de administrador" in page and "criar-usuario" in page and BEFORE not in page
    r = c.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"})
    assert "criar-usuario" in parse_qs(urlsplit(r.headers["location"]).query)["ok"][0]


def _backup_of(kind: str, app, settings, tmp_path) -> bk.BackupInfo:
    if kind == "atual":
        return bk.create_backup(settings.database_url, settings.backup_dir, label="atual")
    old = tmp_path / "antigo.db"
    if kind == "legado":
        make_legacy(old)
    else:  # migração pendente
        mig._run(url(old), lambda cfg: command.upgrade(cfg, "0002"))
    return bk.create_backup(url(old), settings.backup_dir, label="antigo")


@pytest.mark.parametrize("kind,param,cmd", [("atual", "ok", "redefinir-senha"), ("legado", "ok", "criar-usuario"),
                                            ("pendente", "err", "criar-usuario")])
def test_web_restore_notice_ends_with_the_command_and_nothing_glued_to_it(app, user, settings, tmp_path,
                                                                         kind, param, cmd):
    b = _backup_of(kind, app, settings, tmp_path)
    c = make_client(app, open_session(app))
    r = c.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"})
    msg = parse_qs(urlsplit(r.headers["location"]).query)[param][0]
    assert msg.endswith(f"rode no terminal: python -m app.auth {cmd}") or msg.endswith(
        f"Crie uma no terminal: python -m app.auth {cmd}")
    assert msg.count("python -m app.auth") == 1 and ".." not in msg and "  " not in msg
    assert ("revisão 0003" in msg) == (kind == "legado") and ("app.dbtools migrar" in msg) == (kind == "pendente")


def test_login_page_explains_how_to_reset(anon):
    page = anon.get("/login").text
    assert "python -m app.auth redefinir-senha" in page and "ainda não está disponível" not in page
