"""Etapa 3.5: redefinição de senha pelo terminal e as correções de login ligadas a ela.

Tudo roda em bancos temporários. As senhas são geradas a cada execução.
"""
import secrets
import sqlite3
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DatabaseError

from app.auth import __main__ as auth_cli
from app.auth import login as login_mod
from app.auth import passwords as pw
from app.auth.accounts import only_account, reset_password
from app.auth.passwords import AccountError
from app.auth.sessions import COOKIE_NAME
from app.models import LoginAttempt, User, UserSession

from .conftest import TEST_USER, add_user, make_client, open_session
from .test_database import dump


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
