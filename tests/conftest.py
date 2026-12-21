import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

FIX = Path(__file__).parent / "fixtures"
# A aplicação só aceita Host local e, em POST, Origin/Referer da própria aplicação (app/security.py).
BASE_URL = "http://127.0.0.1:8000"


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


@pytest.fixture
def client(app):
    return TestClient(app, base_url=BASE_URL, headers={"Origin": BASE_URL}, follow_redirects=False)


@pytest.fixture
def db(app):
    s = app.state.db.SessionLocal()
    yield s
    s.close()
