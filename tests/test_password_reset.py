"""Etapa 3.5: redefinição de senha pelo terminal e as correções de login ligadas a ela.

Tudo roda em bancos temporários. As senhas são geradas a cada execução.
"""
import secrets
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import select

from app.auth import login as login_mod
from app.auth import passwords as pw
from app.auth.sessions import COOKIE_NAME
from app.models import LoginAttempt, UserSession

from .conftest import TEST_USER, add_user, make_client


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
