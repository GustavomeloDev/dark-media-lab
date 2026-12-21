import json
import secrets
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import csrf
from app.auth.passwords import hash_password
from app.auth.sessions import COOKIE_NAME, SessionPolicy, create_session
from app.config import Settings
from app.main import create_app
from app.models import User

FIX = Path(__file__).parent / "fixtures"
# A aplicação só aceita Host local e, em POST, Origin/Referer da própria aplicação (app/security.py).
BASE_URL = "http://127.0.0.1:8000"
TEST_USER = "operador"


def wiki_payload(base=100, recent=250, days=28):
    views = [base] * (days - 7) + [recent] * 7
    return {"items": [{"views": v, "timestamp": f"202612{i:02d}00"} for i, v in enumerate(views, 1)]}


def mock_handler(request: httpx.Request) -> httpx.Response:
    host, path = request.url.host, request.url.path
    if host == "trends.google.com":
        return httpx.Response(200, text=(FIX / "trends.xml").read_text(encoding="utf-8"))
    if host == "news.google.com":
        return httpx.Response(200, text=(FIX / "news.xml").read_text(encoding="utf-8"))
    if host == "wikimedia.org":
        if "Inexistente" in path:
            return httpx.Response(404, json={"title": "Not found"})
        return httpx.Response(200, text=json.dumps(wiki_payload()))
    return httpx.Response(404)


def _fingerprint(path: Path) -> str | None:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


@pytest.fixture(scope="session", autouse=True)
def real_database_untouched():
    """Garante que nenhum teste lê/grava o banco real nem os backups reais (conferido por hash)."""
    from app.config import BASE_DIR
    real_db, real_backups = BASE_DIR / "data" / "dml.db", BASE_DIR / "data" / "backups"
    listing = lambda: sorted((p.name, _fingerprint(p)) for p in real_backups.glob("*")) if real_backups.exists() else None  # noqa: E731
    before = (_fingerprint(real_db), listing())
    yield
    assert (_fingerprint(real_db), listing()) == before, "data/dml.db ou data/backups mudou durante os testes"


@pytest.fixture
def mock_http():
    with httpx.Client(transport=httpx.MockTransport(mock_handler)) as c:
        yield c


@pytest.fixture
def settings(tmp_path):
    return Settings(database_url=f"sqlite:///{tmp_path / 'test.db'}", log_dir=tmp_path / "logs",
                    backup_dir=tmp_path / "backups", request_delay=0, llm_provider="none")


@pytest.fixture
def app(settings, mock_http):
    return create_app(settings, http_client=mock_http)


# ---------------------------------------------------------------- login (Etapa 3.3)
@pytest.fixture(scope="session")
def test_password() -> str:
    """Senha gerada a cada execução dos testes (nunca fixa no código)."""
    return secrets.token_urlsafe(18)


@pytest.fixture(scope="session")
def test_password_hash(test_password) -> str:
    return hash_password(test_password)  # um scrypt por execução, reaproveitado


def add_user(app, password_hash: str, username: str = TEST_USER, active: bool = True) -> int:
    with app.state.db.SessionLocal() as db:
        user = User(username=username, password_hash=password_hash, is_active=active)
        db.add(user)
        db.commit()
        return user.id


def open_session(app, username: str = TEST_USER) -> str:
    """Sessão criada pelo serviço (mesmo código do login), sem passar pelo scrypt."""
    with app.state.db.SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == username))
        return create_session(db, user, app.state.clock(), SessionPolicy.from_settings(app.state.settings))


class AppClient(TestClient):
    """TestClient que, com `auto_csrf`, inclui o token CSRF da sessão atual (cookie do próprio
    cliente) em POST/PUT/PATCH/DELETE, como o navegador faz ao enviar os formulários da aplicação.
    Os testes de CSRF usam `auto_csrf=False` para enviar exatamente o que querem."""

    def __init__(self, *args, auto_csrf: bool = True, **kwargs):
        super().__init__(*args, **kwargs)
        self.auto_csrf = auto_csrf

    def request(self, method, url, *args, **kwargs):
        session = self.cookies.get(COOKIE_NAME)
        if self.auto_csrf and session and method.upper() not in csrf.SAFE_METHODS:
            data = kwargs.get("data")
            if data is None:
                kwargs["data"] = {csrf.FIELD: csrf.token_for(session)}
            elif isinstance(data, dict) and csrf.FIELD not in data:
                kwargs["data"] = {**data, csrf.FIELD: csrf.token_for(session)}
        return super().request(method, url, *args, **kwargs)


def make_client(app, token: str | None = None, origin: bool = True, auto_csrf: bool = True) -> AppClient:
    c = AppClient(app, base_url=BASE_URL, headers={"Origin": BASE_URL} if origin else None, follow_redirects=False,
                  auto_csrf=auto_csrf)
    if token:
        c.cookies.set(COOKIE_NAME, token)
    return c


@pytest.fixture
def auth_token(app, test_password_hash) -> str:
    add_user(app, test_password_hash)
    return open_session(app)


@pytest.fixture
def client(app, auth_token):
    """Cliente autenticado (sessão real no banco temporário) que envia Origin da aplicação."""
    return make_client(app, auth_token)


@pytest.fixture
def anon(app):
    """Cliente sem sessão (envia Origin da aplicação)."""
    return make_client(app)


@pytest.fixture
def db(app):
    s = app.state.db.SessionLocal()
    yield s
    s.close()
