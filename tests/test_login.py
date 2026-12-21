"""Etapa 3.3: login, sessão, logout, proteção de rotas e limite de tentativas.

Tudo roda em bancos temporários, com relógio injetado (sem time.sleep).
"""
import hashlib
import logging
import shutil
import sqlite3
import statistics
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import func, select

from app.auth import passwords as pw
from app.auth.login import FAILED, LOCKED
from app.auth.middleware import safe_next
from app.auth.sessions import COOKIE_NAME, TOUCH_INTERVAL, hash_token
from app.config import Settings
from app.dbtools import backup as bk
from app.dbtools import migrations as mig
from app.dbtools.__main__ import main as dbtools_cli
from app.main import create_app
from app.models import LoginAttempt, Pauta, User, UserSession

from .conftest import TEST_USER, add_user, make_client, open_session
from .test_database import dump, make_legacy, revision, sha, url

T0 = datetime(2026, 12, 21, 12, 0, 0)


class FakeClock:
    def __init__(self, now: datetime = T0):
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kw) -> None:
        self.now += timedelta(**kw)


@pytest.fixture
def clock(app):
    c = FakeClock()
    app.state.clock = c
    return c


@pytest.fixture
def user(app, test_password_hash):
    return add_user(app, test_password_hash)


def login(c, username, password, next_url=None):
    data = {"username": username, "password": password}
    if next_url is not None:
        data["next"] = next_url
    return c.post("/login", data=data)


def error_text(r) -> str:
    start = r.text.index('role="alert"')
    return r.text[r.text.index(">", start) + 1:r.text.index("</div>", start)].strip()


def rows(app, model):
    with app.state.db.SessionLocal() as db:
        return db.scalars(select(model)).all()


def is_logged_in(c) -> bool:
    r = c.get("/")
    return r.status_code == 200


# ---------------------------------------------------------------- login
def test_login_success_creates_session_and_redirects(app, anon, user, test_password, clock):
    r = login(anon, "  OPERADOR ", test_password, "/pautas?channel=1")
    assert r.status_code == 303 and r.headers["location"] == "/pautas?channel=1"
    assert COOKIE_NAME in anon.cookies
    page = anon.get("/")
    assert page.status_code == 200
    assert f"<strong>{TEST_USER}</strong>" in page.text and 'action="/logout"' in page.text
    [u] = rows(app, User)
    assert u.last_login_at == T0
    [s] = rows(app, UserSession)
    assert s.created_at == s.last_seen_at == T0 and s.revoked_at is None


def test_each_login_creates_a_new_session(app, user, test_password, clock):
    a, b = make_client(app), make_client(app)
    assert login(a, TEST_USER, test_password).status_code == 303
    assert login(b, TEST_USER, test_password).status_code == 303
    assert a.cookies[COOKIE_NAME] != b.cookies[COOKIE_NAME]
    assert len(rows(app, UserSession)) == 2 and is_logged_in(a) and is_logged_in(b)


def test_login_failure_shows_generic_error_without_cookie(anon, user, test_password):
    r = login(anon, TEST_USER, test_password + "x")
    assert r.status_code == 401 and error_text(r) == FAILED
    assert COOKIE_NAME not in anon.cookies and "set-cookie" not in r.headers
    assert test_password not in r.text


def test_same_message_for_unknown_wrong_password_and_inactive(app, anon, test_password, test_password_hash):
    add_user(app, test_password_hash)
    add_user(app, test_password_hash, username="inativo", active=False)
    cases = [("fantasma", test_password), (TEST_USER, "senha-errada-123"), ("inativo", test_password),
             ("nome inválido!", test_password), ("", "")]
    answers = {(r.status_code, error_text(r)) for r in (login(anon, u, p) for u, p in cases)}
    assert answers == {(401, FAILED)}
    assert COOKIE_NAME not in anon.cookies


def test_every_failure_costs_exactly_one_scrypt_with_the_same_parameters(app, anon, test_password,
                                                                          test_password_hash, monkeypatch):
    add_user(app, test_password_hash)
    add_user(app, test_password_hash, username="inativo", active=False)
    pw._dummy_hash()  # gerado uma vez por processo; fora da contagem
    calls = []
    real = pw._scrypt
    monkeypatch.setattr(pw, "_scrypt", lambda *a: calls.append(a[2:]) or real(*a))
    cases = [("fantasma", test_password), (TEST_USER, "senha-errada-123"), ("inativo", test_password),
             (TEST_USER, ""), ("fantasma", ""), (TEST_USER, "x" * 300), ("nome inválido!", "abc")]
    for u, p in cases:
        calls.clear()
        login(anon, u, p)
        assert calls == [(pw.SCRYPT_N, pw.SCRYPT_R, pw.SCRYPT_P, pw.DKLEN)], (u, len(p))


def test_response_time_does_not_reveal_whether_user_exists(app, anon, test_password_hash):
    """Medição real (sem mocks): mediana de 5 tentativas por caso, com folga generosa."""
    add_user(app, test_password_hash)
    add_user(app, test_password_hash, username="inativo", active=False)

    def median(username):
        times = []
        for i in range(5):
            t = time.perf_counter()
            login(anon, username, f"errada-{i}-xxxxxxxx")
            times.append(time.perf_counter() - t)
        return statistics.median(times)
    login(anon, "aquecimento", "x" * 12)
    base = median(TEST_USER)
    for other in ("fantasma", "inativo"):
        assert 0.5 < median(other) / base < 2.0, other


def test_login_post_still_requires_same_origin(app, user, test_password):
    c = make_client(app, origin=False)
    r = c.post("/login", data={"username": TEST_USER, "password": test_password},
               headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and COOKIE_NAME not in c.cookies
    assert rows(app, UserSession) == [] and rows(app, LoginAttempt) == []


def test_login_page_is_accessible_and_has_no_inline_script(anon):
    r = anon.get("/login")
    assert r.status_code == 200
    assert 'autocomplete="username"' in r.text and 'autocomplete="current-password"' in r.text
    assert 'type="password"' in r.text and 'action="/login"' in r.text
    assert "<script" not in r.text.lower()


def test_failed_login_error_is_announced_to_screen_readers(anon, user):
    r = login(anon, TEST_USER, "senha-errada-123")
    assert 'role="alert"' in r.text and 'aria-describedby="login-erro"' in r.text


# ---------------------------------------------------------------- limite de tentativas
def fail(c, username="operador", n=1):
    return [login(c, username, f"senha-errada-{i:03d}").status_code for i in range(n)]


def test_five_failures_lock_the_name_and_locked_attempts_do_not_verify(app, anon, user, test_password, clock,
                                                                        monkeypatch):
    assert fail(anon, n=5) == [401] * 5
    calls = []
    real = pw._scrypt
    monkeypatch.setattr(pw, "_scrypt", lambda *a: calls.append(1) or real(*a))
    r = login(anon, TEST_USER, test_password)  # senha CERTA, mas bloqueado
    assert r.status_code == 429 and error_text(r) == LOCKED
    assert calls == [] and COOKIE_NAME not in anon.cookies
    assert len(rows(app, LoginAttempt)) == 5, "tentativa bloqueada não é registrada"


def test_lock_expires_after_lock_minutes(anon, user, test_password, clock):
    fail(anon, n=4)
    clock.advance(minutes=3)
    fail(anon)  # 5ª falha: o bloqueio conta daqui
    clock.advance(minutes=14, seconds=59)
    assert login(anon, TEST_USER, test_password).status_code == 429
    clock.advance(seconds=1)
    assert login(anon, TEST_USER, test_password).status_code == 303


def test_attempts_during_lock_do_not_extend_it(anon, user, test_password, clock):
    fail(anon, n=5)
    for _ in range(4):
        clock.advance(minutes=3)
        assert login(anon, TEST_USER, "senha-errada-xyz").status_code == 429
    clock.advance(minutes=3)  # 15 min depois da 5ª falha
    assert login(anon, TEST_USER, test_password).status_code == 303


def test_failures_outside_the_window_do_not_lock(anon, user, test_password, clock):
    for _ in range(6):
        fail(anon)
        clock.advance(minutes=4)  # nunca 5 falhas em menos de 15 min
    assert login(anon, TEST_USER, test_password).status_code == 303


def test_success_resets_the_failure_count(app, user, test_password, clock):
    c = make_client(app)
    assert fail(c, n=4) == [401] * 4
    assert login(c, TEST_USER, test_password).status_code == 303
    c2 = make_client(app)
    assert fail(c2, n=4) == [401] * 4
    assert login(c2, TEST_USER, test_password).status_code == 303


def test_unknown_names_are_locked_too_and_per_normalized_name(app, anon, user, test_password, clock):
    assert fail(anon, "fantasma", n=5) == [401] * 5
    r = login(anon, "  FANTASMA ", "qualquer-coisa")
    assert r.status_code == 429 and error_text(r) == LOCKED
    assert login(anon, TEST_USER, test_password).status_code == 303, "outros nomes não são afetados"


def test_lock_response_is_the_same_for_existing_and_unknown_names(app, user, clock):
    a, b = make_client(app), make_client(app)
    fail(a, TEST_USER, n=5)
    fail(b, "fantasma", n=5)
    ra, rb = login(a, TEST_USER, "x"), login(b, "fantasma", "x")
    assert (ra.status_code, error_text(ra)) == (rb.status_code, error_text(rb)) == (429, LOCKED)


def test_lock_survives_restart(app, settings, user, test_password, clock):
    fail(make_client(app), n=5)
    app.state.db.engine.dispose()
    app2 = create_app(settings)
    app2.state.clock = clock
    c = make_client(app2)
    assert login(c, TEST_USER, test_password).status_code == 429
    clock.advance(minutes=15)
    assert login(c, TEST_USER, test_password).status_code == 303
    app2.state.db.engine.dispose()


def test_long_usernames_are_truncated_and_old_attempts_cleaned(app, anon, clock):
    fail(anon, "a" * 500, n=1)
    [a] = rows(app, LoginAttempt)
    assert a.username == "a" * 64
    clock.advance(minutes=31)  # janela + bloqueio
    fail(anon, "outro", n=1)
    assert [x.username for x in rows(app, LoginAttempt)] == ["outro"]


# ---------------------------------------------------------------- sessão
@pytest.fixture
def logged(app, user, clock):
    token = open_session(app)
    return make_client(app, token), token


def session_row(app, token) -> UserSession:
    with app.state.db.SessionLocal() as db:
        return db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))


def test_session_expires_after_idle_time(app, logged, clock):
    c, _ = logged
    clock.advance(hours=7, minutes=59)
    assert is_logged_in(c)
    clock.advance(hours=8)  # 8 h desde o último uso
    r = c.get("/pautas")
    assert r.status_code == 303 and r.headers["location"].startswith("/login")


def test_session_expires_at_absolute_maximum_even_if_used(app, logged, clock):
    c, _ = logged
    for _ in range(3):
        clock.advance(hours=7)
        assert is_logged_in(c)  # 7 h, 14 h, 21 h: uso contínuo
    clock.advance(hours=2, minutes=59)
    assert is_logged_in(c)  # 23h59
    clock.advance(minutes=1)  # 24 h desde a criação
    assert not is_logged_in(c)


def test_last_seen_is_updated_at_most_every_60_seconds(app, logged, clock):
    c, token = logged
    clock.advance(seconds=30)
    assert is_logged_in(c) and session_row(app, token).last_seen_at == T0
    clock.advance(seconds=29)
    assert is_logged_in(c) and session_row(app, token).last_seen_at == T0
    clock.advance(seconds=1)  # 60 s desde o último registro
    assert is_logged_in(c) and session_row(app, token).last_seen_at == T0 + TOUCH_INTERVAL
    # o deslizamento conta do último uso registrado
    clock.advance(hours=7, minutes=59)
    assert is_logged_in(c)


def test_token_is_stored_only_as_sha256(app, settings, logged):
    _, token = logged
    row = session_row(app, token)
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest() != token
    assert len(token) >= 43  # 256 bits em base64url
    assert token not in repr(row) and row.token_hash not in repr(row)
    app.state.db.engine.dispose()
    raw = Path(settings.database_url.removeprefix("sqlite:///")).read_bytes()
    assert token.encode() not in raw


def test_logout_revokes_on_server_and_old_token_stops_working(app, logged, clock):
    c, token = logged
    r = c.post("/logout")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith(f"{COOKIE_NAME}=") and ("max-age=0" in cookie or "expires=" in cookie)
    assert session_row(app, token).revoked_at == T0
    replay = make_client(app, token)  # alguém que guardou o token antigo
    r = replay.get("/")
    assert r.status_code == 303 and r.headers["location"].startswith("/login")


def test_logout_requires_post_and_same_origin(app, logged):
    c, token = logged
    assert c.get("/logout").status_code == 405
    evil = make_client(app, token, origin=False)
    assert evil.post("/logout", headers={"Origin": "http://evil.example"}).status_code == 403
    assert session_row(app, token).revoked_at is None


def test_inactive_user_loses_existing_session(app, logged):
    c, _ = logged
    assert is_logged_in(c)
    with app.state.db.SessionLocal() as db:
        db.scalar(select(User)).is_active = False
        db.commit()
    assert not is_logged_in(c)


@pytest.mark.parametrize("value", ["", "abc", "x" * 43, "!" * 43, "a" * 5000])
def test_garbage_cookies_are_rejected_and_cleared(app, user, value):
    c = make_client(app, value)
    r = c.get("/pautas")
    assert r.status_code == 303 and r.headers["location"].startswith("/login")


def test_session_cookie_attributes(app, anon, user, test_password):
    r = login(anon, TEST_USER, test_password)
    attrs = [a.strip().lower() for a in r.headers["set-cookie"].split(";")]
    assert attrs[0].startswith(f"{COOKIE_NAME}=")
    assert "httponly" in attrs and "samesite=strict" in attrs and "path=/" in attrs
    assert "secure" not in attrs
    assert not any(a.startswith(("max-age", "expires")) for a in attrs), "cookie de sessão do navegador"


def test_secure_cookie_when_configured(tmp_path, mock_http, test_password, test_password_hash):
    s = Settings(database_url=f"sqlite:///{tmp_path / 'sec.db'}", log_dir=tmp_path / "logs",
                 backup_dir=tmp_path / "bk", request_delay=0, cookie_secure=True)
    app = create_app(s, http_client=mock_http)
    add_user(app, test_password_hash)
    r = login(make_client(app), TEST_USER, test_password)
    assert "secure" in [a.strip().lower() for a in r.headers["set-cookie"].split(";")]
    app.state.db.engine.dispose()


# ---------------------------------------------------------------- proteção das rotas
@pytest.mark.parametrize("path", ["/", "/pautas", "/radar", "/database", "/settings", "/calendar", "/scripts",
                                  "/channels", "/hooks", "/opportunities", "/pautas/export.csv"])
def test_protected_pages_redirect_to_login_with_next(anon, path):
    r = anon.get(path)
    assert r.status_code == 303
    assert r.headers["location"] in ("/login", f"/login?next={path.replace('/', '%2F')}")
    assert "/login" in r.headers["location"]


def test_next_keeps_the_query_string(anon):
    r = anon.get("/pautas?channel=1&q=fé")
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=%2Fpautas%3Fchannel%3D1%26q%3Df%25C3%25A9"


def test_unknown_routes_and_api_docs_do_not_leak_without_login(anon):
    for path in ["/nao-existe", "/docs", "/redoc", "/openapi.json", "/database/restore?name=x"]:
        r = anon.get(path)
        assert r.status_code == 303 and r.headers["location"].startswith("/login"), path
        assert "openapi" not in r.text.lower()


def test_post_without_login_redirects_without_executing(app, anon, user):
    with app.state.db.SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(Pauta))
    for path in ["/pautas/new", "/database/backup", "/logout", "/nao-existe"]:
        r = anon.post(path, data={"channel_id": "1", "title": "Não pode", "format": "short_narrado", "rotulo": "x"})
        assert r.status_code == 303 and r.headers["location"] == "/login", path
    with app.state.db.SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Pauta)) == before
    assert not Path(app.state.settings.backup_dir).exists() or not bk.list_backups(app.state.settings.backup_dir)
    for method in ["PUT", "PATCH", "DELETE"]:
        assert anon.request(method, "/pautas/1").status_code == 303


def test_static_and_login_are_public(anon):
    assert anon.get("/static/app.css").status_code == 200
    assert anon.get("/static/app.js").status_code == 200
    assert anon.get("/login").status_code == 200


def test_login_page_redirects_when_already_logged_in(client):
    r = client.get("/login")
    assert r.status_code == 303 and r.headers["location"] == "/"
    r = client.post("/login", data={"username": "x", "password": "y"})
    assert r.status_code == 303 and r.headers["location"] == "/"


@pytest.mark.parametrize("value", [
    "//evil.com", "https://evil.com", "http://evil.com/x", "\\\\evil.com", "/\\evil.com", "\\/evil.com",
    "%2f%2fevil.com", "/%2f%2fevil.com", "/%2F%2Fevil.com", "/%252f%252fevil.com", "/%5cevil.com",
    "javascript:alert(1)", "evil.com", "/ok\r\nSet-Cookie: x=1", "/ok%0d%0aSet-Cookie:x", "/a\x00b", "/a\tb",
    "///evil.com", "/%09/evil.com", "", "/" + "a" * 3000, "data:text/html,oi", "/\t/evil.com",
])
def test_malicious_next_falls_back_to_root(value, app, anon, user, test_password):
    assert safe_next(value) == "/"
    r = login(anon, TEST_USER, test_password, value)
    assert r.status_code == 303 and r.headers["location"] == "/"


@pytest.mark.parametrize("value", ["/", "/pautas", "/pautas?channel=1&q=x", "/database?ok=Banco%20restaurado",
                                   "/pautas/3#hooks"])
def test_internal_next_is_kept(value):
    assert safe_next(value) == value


@pytest.mark.parametrize("value", ["  /x", " //evil.com", None, 123, b"/x"])
def test_next_must_be_an_exact_internal_path(value):
    assert safe_next(value) == "/"


def test_get_login_does_not_echo_unsafe_next(anon):
    r = anon.get("/login", params={"next": "//evil.com"})
    assert 'name="next" value="/"' in r.text


def test_cache_control_no_store(client, anon):
    for r in [client.get("/"), client.get("/pautas"), client.get("/nao-existe"), anon.get("/login"),
              anon.get("/pautas"), login(anon, "fantasma", "x" * 12)]:
        assert r.headers.get("cache-control") == "no-store", r.request.url
    assert client.get("/static/app.css").headers.get("cache-control") != "no-store"


def test_layout_shows_user_and_logout_button(client):
    page = client.get("/pautas").text
    assert f"<strong>{TEST_USER}</strong>" in page
    assert '<form method="post" action="/logout"' in page and ">Sair</button>" in page


def test_database_error_during_session_check_is_503_not_open(app, logged, settings):
    c, _ = logged
    app.state.db.engine.dispose()
    con = sqlite3.connect(settings.database_url.removeprefix("sqlite:///"))
    con.execute("DROP TABLE sessions")
    con.commit()
    con.close()
    r = c.get("/pautas")
    assert r.status_code == 503 and "dbtools" in r.text


# ---------------------------------------------------------------- configurações
@pytest.mark.parametrize("name, value, expected", [
    ("SESSION_IDLE_HOURS", "abc", 8), ("SESSION_IDLE_HOURS", "0", 8), ("SESSION_IDLE_HOURS", "-3", 8),
    ("SESSION_IDLE_HOURS", "2.5", 8), ("SESSION_IDLE_HOURS", "4", 4), ("SESSION_MAX_HOURS", "9999", 24),
    ("SESSION_MAX_HOURS", "12", 12), ("LOGIN_MAX_FAILURES", "0", 5), ("LOGIN_MAX_FAILURES", "3", 3),
    ("LOGIN_WINDOW_MINUTES", "", 15), ("LOGIN_WINDOW_MINUTES", "1441", 15), ("LOGIN_LOCK_MINUTES", "x", 15),
    ("LOGIN_LOCK_MINUTES", "30", 30),
])
def test_invalid_auth_settings_fall_back_to_defaults(monkeypatch, name, value, expected):
    monkeypatch.setenv(f"DML_{name}", value)
    assert getattr(Settings(_env_file=None), name.lower()) == expected


@pytest.mark.parametrize("value, expected", [("true", True), ("1", True), ("FALSE", False), ("0", False),
                                             ("talvez", False), ("", False)])
def test_cookie_secure_setting(monkeypatch, value, expected):
    monkeypatch.setenv("DML_COOKIE_SECURE", value)
    assert Settings(_env_file=None).cookie_secure is expected


def test_defaults_when_absent(monkeypatch):
    for n in ["SESSION_IDLE_HOURS", "SESSION_MAX_HOURS", "LOGIN_MAX_FAILURES", "LOGIN_WINDOW_MINUTES",
              "LOGIN_LOCK_MINUTES", "COOKIE_SECURE"]:
        monkeypatch.delenv(f"DML_{n}", raising=False)
    s = Settings(_env_file=None)
    assert (s.session_idle_hours, s.session_max_hours, s.login_max_failures, s.login_window_minutes,
            s.login_lock_minutes, s.cookie_secure) == (8, 24, 5, 15, 15, False)


def test_configured_limits_are_used(tmp_path, mock_http, test_password, test_password_hash):
    s = Settings(database_url=f"sqlite:///{tmp_path / 'cfg.db'}", log_dir=tmp_path / "logs",
                 backup_dir=tmp_path / "bk", request_delay=0, login_max_failures=2, session_idle_hours=1)
    app = create_app(s, http_client=mock_http)
    app.state.clock = clock = FakeClock()
    add_user(app, test_password_hash)
    c = make_client(app)
    assert fail(c, n=2) == [401, 401] and login(c, TEST_USER, test_password).status_code == 429
    clock.advance(minutes=15)
    assert login(c, TEST_USER, test_password).status_code == 303
    clock.advance(hours=1)
    assert not is_logged_in(c)
    app.state.db.engine.dispose()


# ---------------------------------------------------------------- migração 0003
def test_new_database_reaches_head_0003(app, settings):
    assert mig.head_revision() == "0003"
    assert revision(Path(settings.database_url.removeprefix("sqlite:///"))) == "0003"


def test_upgrade_0002_to_0003_preserves_data_and_only_adds_two_tables(tmp_path):
    db = tmp_path / "v0002.db"
    mig._run(url(db), lambda cfg: command.upgrade(cfg, "0002"))
    con = sqlite3.connect(db)
    con.execute("INSERT INTO channels (slug, name, niche, editorial_goal, guidelines, keywords, news_queries, "
                "wiki_articles, requires_claim_classification, color, active, created_at) VALUES "
                "('c', 'Canal', '', '', '', '[]', '[]', '[]', 0, '#000', 1, '2026-01-01 00:00:00')")
    con.execute("INSERT INTO users (username, password_hash, is_active, created_at, updated_at) VALUES "
                "('admin', 'scrypt$x', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00')")
    con.commit()
    con.close()
    before, copy = dump(db), tmp_path / "copia.db"
    shutil.copyfile(db, copy)

    r = mig.migrate(url(db), tmp_path / "bk")

    assert r["action"] == "migrado" and revision(db) == "0003" and r["backup"].check.ok
    after = dump(db)
    assert after.pop("sessions") == [] and after.pop("login_attempts") == []
    assert after == before
    from app.dbtools.sqlite_util import schema_signature
    c1, c2 = sqlite3.connect(copy), sqlite3.connect(db)
    try:
        s1, s2 = schema_signature(c1), schema_signature(c2)
    finally:
        c1.close()
        c2.close()
    assert set(s2) - set(s1) == {"sessions", "login_attempts"}
    assert {t: s2[t] for t in s1} == s1


def test_downgrade_of_0003_is_blocked(tmp_path):
    db = tmp_path / "head.db"
    mig.migrate(url(db), tmp_path / "bk")
    with pytest.raises(NotImplementedError, match="restauração de backup"):
        mig._run(url(db), lambda cfg: command.downgrade(cfg, "0002"))
    assert revision(db) == "0003"


def test_startup_refuses_database_at_0002(tmp_path):
    db = tmp_path / "v0002.db"
    mig._run(url(db), lambda cfg: command.upgrade(cfg, "0002"))
    h = sha(db)
    s = Settings(database_url=url(db), log_dir=tmp_path / "logs", backup_dir=tmp_path / "bk", request_delay=0)
    with pytest.raises(mig.DatabaseNotReady, match=r"0003 \(não destrutiva\).*migrar"):
        create_app(s)
    assert sha(db) == h and not (tmp_path / "bk").exists()


def test_deleting_a_user_cascades_to_sessions(app, logged):
    with app.state.db.SessionLocal() as db:
        db.delete(db.scalar(select(User)))
        db.commit()
    assert rows(app, UserSession) == []


# ---------------------------------------------------------------- restauração
def legacy_backup(tmp_path, backup_dir) -> bk.BackupInfo:
    legacy = make_legacy(tmp_path / "v01.db")
    return bk.create_backup(url(legacy), backup_dir, label="v01")


def test_web_restore_of_v0_1_backup_reports_the_resulting_revision(app, client, settings, tmp_path):
    b = legacy_backup(tmp_path, settings.backup_dir)
    r = client.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"})
    assert r.status_code == 303 and "ok=" in r.headers["location"]
    from urllib.parse import parse_qs, urlsplit
    msg = parse_qs(urlsplit(r.headers["location"]).query)["ok"][0]
    assert "marcado com a linha de base (0001) e atualizado até a revisão 0003" in msg
    assert revision(Path(settings.database_url.removeprefix("sqlite:///"))) == "0003"
    # o backup da v0.1 não tem contas: quem restaurou precisa entrar de novo (com a mensagem preservada)
    r = client.get("/database")
    assert r.status_code == 303 and r.headers["location"].startswith("/login?next=%2Fdatabase")


def test_cli_restore_of_v0_1_backup_reports_the_resulting_revision(tmp_path, monkeypatch, capsys):
    live = tmp_path / "live.db"
    mig.migrate(url(live), tmp_path / "bk")
    b = legacy_backup(tmp_path, tmp_path / "bk")
    s = Settings(database_url=url(live), backup_dir=tmp_path / "bk", log_dir=tmp_path / "logs")
    monkeypatch.setattr("app.dbtools.__main__.get_settings", lambda: s)
    assert dbtools_cli(["restaurar", str(b.path), "--confirmar", "RESTAURAR"]) == 0
    out = capsys.readouterr().out
    assert "marcado com a linha de base (0001) e atualizado até a revisão 0003" in out
    assert "Banco v0.1 marcado com a linha de base.\n" not in out
    assert revision(live) == "0003"


def test_legacy_message_when_only_stamped():
    assert mig.legacy_result_message({"action": "marcado", "revision": "0001"}) == \
        "Backup da v0.1 marcado com a linha de base (revisão 0001)."


def test_restore_does_not_resurrect_sessions_ended_after_the_backup(app, client, settings, test_password_hash):
    other = open_session(app)  # outra sessão ativa no momento do backup
    assert client.post("/database/backup", data={"rotulo": "com-sessoes"}).status_code == 303
    [b] = bk.list_backups(settings.backup_dir)
    other_client = make_client(app, other)
    assert other_client.post("/logout").status_code == 303  # encerrada depois do backup
    r = client.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"})
    assert r.status_code == 303 and "ok=" in r.headers["location"]
    assert not is_logged_in(make_client(app, other)), "sessão encerrada não volta a valer"
    assert is_logged_in(client), "quem restaurou continua conectado"


def test_cli_restore_ends_all_sessions_from_the_backup(app, settings, monkeypatch, capsys):
    add_user(app, pw.hash_password("senha-de-teste-cli-123"), username="cli")
    token = open_session(app, "cli")
    b = bk.create_backup(settings.database_url, settings.backup_dir, label="cli")
    monkeypatch.setattr("app.dbtools.__main__.get_settings", lambda: settings)
    app.state.db.engine.dispose()
    assert dbtools_cli(["restaurar", str(b.path), "--confirmar", "RESTAURAR"]) == 0
    assert "Sessões de login vindas do backup encerradas: 1" in capsys.readouterr().out
    assert not is_logged_in(make_client(app, token))


# ---------------------------------------------------------------- segredos fora dos logs
def test_no_password_or_token_in_logs_or_output(app, anon, user, test_password, settings, caplog, capsys, clock):
    caplog.set_level(logging.DEBUG)
    login(anon, TEST_USER, test_password + "-errada")
    login(anon, "fantasma", test_password)
    fail(anon, "travado", n=6)
    r = login(anon, TEST_USER, test_password)
    token = anon.cookies[COOKIE_NAME]
    anon.get("/pautas")
    anon.post("/logout")
    out = capsys.readouterr()
    log_files = "".join(p.read_text(encoding="utf-8") for p in Path(settings.log_dir).glob("*.log*"))
    for text in (caplog.text, out.out, out.err, log_files):
        assert test_password not in text and token not in text and hash_token(token) not in text
        assert "scrypt$" not in text
    assert r.status_code == 303 and "login: operador" in caplog.text


def test_database_errors_never_show_parameter_values(app, test_password_hash):
    from sqlalchemy.exc import IntegrityError
    add_user(app, test_password_hash)
    with pytest.raises(IntegrityError) as e:
        add_user(app, test_password_hash)  # nome repetido
    assert test_password_hash not in str(e.value) and "hidden due to hide_parameters" in str(e.value)
