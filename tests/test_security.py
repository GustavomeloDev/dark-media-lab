"""Etapa 3.1 — blindagem sem login: host, origem, cabeçalhos, inicialização e limite de importação."""
import asyncio
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.config import Settings
from app.dbtools import backup as bk
from app.main import create_app
from app.models import Hook, Pauta
from app.security import MAX_IMPORT_BYTES, UnsafeBindError

from .conftest import BASE_URL, make_client

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_HEADERS = {
    "x-frame-options": "DENY",
    "x-content-type-options": "nosniff",
    "referrer-policy": "same-origin",
}


def pautas(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Pauta))


def new_pauta(title="Pauta blindagem"):
    return {"channel_id": "1", "title": title, "format": "short_narrado"}


@pytest.fixture
def bare(app, auth_token):
    """Cliente de teste com host válido e sessão, mas SEM Origin/Referer automáticos."""
    return make_client(app, auth_token, origin=False)


def assert_security_headers(r):
    for k, v in EXPECTED_HEADERS.items():
        assert r.headers.get(k) == v, (k, r.headers.get(k))
    csp = r.headers.get("content-security-policy", "")
    assert "frame-ancestors 'none'" in csp and "script-src 'self'" in csp


# ---------------------------------------------------------------- 1. host
@pytest.mark.parametrize("host", ["evil.example", "testserver", "127.0.0.1.nip.io", "localhost.evil.example",
                                  "192.168.0.10:8000", "0.0.0.0:8000", "127.0.0.2"])
def test_foreign_host_is_rejected_without_internal_details(bare, host):
    r = bare.get("/", headers={"Host": host})
    assert r.status_code == 400
    assert r.text == "Requisição recusada: host não permitido."
    assert_security_headers(r)


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.1:8000", "localhost", "localhost:5000", "[::1]:8000"])
def test_local_hosts_are_accepted(bare, host):
    assert bare.get("/", headers={"Host": host}).status_code == 200


def test_missing_host_header_is_rejected(app):
    status, _, _ = asgi_call(app, "GET", "/", headers=[])
    assert status == 400


# ---------------------------------------------------------------- 2. origem
@pytest.mark.parametrize("headers", [
    {"Origin": "http://evil.example"},
    {"Origin": "null"},
    {},  # sem Origin e sem Referer
    {"Referer": "http://evil.example/pagina"},
    {"Origin": "http://127.0.0.1:9999"},  # porta diferente
    {"Origin": "https://127.0.0.1:8000"},  # esquema diferente
    {"Origin": "http://localhost:8000"},  # host diferente do Host da requisição
    {"Origin": "http://evil.example", "Referer": f"{BASE_URL}/pautas"},  # Origin tem prioridade
    {"Referer": "not a url"},
], ids=["origin-externo", "origin-null", "sem-origem", "referer-externo", "porta", "esquema", "host",
        "origin-ganha-do-referer", "referer-invalido"])
def test_state_changing_request_from_other_origin_is_rejected(bare, db, headers):
    before = pautas(db)
    r = bare.post("/pautas/new", data=new_pauta(), headers=headers)
    assert r.status_code == 403
    assert "Requisição recusada" in r.text and "Nada foi alterado" in r.text
    assert_security_headers(r)
    assert pautas(db) == before


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_other_unsafe_methods_also_checked(bare, method):
    assert bare.request(method, "/pautas/1", headers={"Origin": "http://evil.example"}).status_code == 403


def test_same_origin_post_is_accepted(client, db):
    before = pautas(db)
    r = client.post("/pautas/new", data=new_pauta("Via Origin"))
    assert r.status_code == 303 and pautas(db) == before + 1


def test_same_origin_referer_without_origin_is_accepted(bare, db):
    before = pautas(db)
    r = bare.post("/pautas/new", data=new_pauta("Via Referer"), headers={"Referer": f"{BASE_URL}/pautas/new"})
    assert r.status_code == 303 and pautas(db) == before + 1


@pytest.mark.parametrize("path", ["/", "/pautas", "/radar", "/database", "/settings", "/static/app.js"])
def test_get_works_without_origin_or_referer(bare, path):
    assert bare.get(path).status_code == 200
    assert bare.head(path).status_code in (200, 405)
    assert bare.options(path).status_code in (200, 405)  # não é bloqueado pela checagem de origem


# ---------------------------------------------------------------- 3. cabeçalhos
def test_security_headers_on_all_kinds_of_response(client, bare):
    responses = [client.get("/"), client.get("/static/app.css"), client.get("/nao-existe"),
                 client.post("/pautas/new", data=new_pauta()),
                 bare.post("/pautas/new", data=new_pauta()), bare.get("/", headers={"Host": "evil.example"})]
    assert [r.status_code for r in responses] == [200, 200, 404, 303, 403, 400]
    for r in responses:
        assert_security_headers(r)


# ---------------------------------------------------------------- 4. inicialização
@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.10", "example.com", "127.0.0.2", ""])
def test_create_app_refuses_non_loopback_host(tmp_path, host):
    db = tmp_path / "nao_deve_existir.db"
    s = Settings(database_url=f"sqlite:///{db}", log_dir=tmp_path / "logs", backup_dir=tmp_path / "bk", host=host)
    with pytest.raises(UnsafeBindError, match="só pode escutar"):
        create_app(s)
    assert not db.exists() and not (tmp_path / "logs").exists(), "a recusa vem antes de qualquer acesso"


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_create_app_accepts_loopback_host(tmp_path, host):
    s = Settings(database_url=f"sqlite:///{tmp_path / 'ok.db'}", log_dir=tmp_path / "logs",
                 backup_dir=tmp_path / "bk", host=host)
    create_app(s).state.db.engine.dispose()


def test_python_m_app_refuses_non_loopback_host(tmp_path):
    db = tmp_path / "nao_deve_existir.db"
    env = {**os.environ, "DML_HOST": "0.0.0.0", "DML_DATABASE_URL": f"sqlite:///{db}",
           "DML_LOG_DIR": str(tmp_path / "logs"), "DML_BACKUP_DIR": str(tmp_path / "bk"),
           "PYTHONIOENCODING": "utf-8"}
    env.pop("DML_RELOAD", None)
    r = subprocess.run([sys.executable, "-m", "app"], cwd=ROOT, env=env, capture_output=True, timeout=60)
    err = r.stderr.decode("utf-8", errors="strict")
    assert r.returncode == 2, err
    assert "O servidor não foi iniciado" in err and "0.0.0.0" in err and "127.0.0.1" in err
    assert not db.exists()


# ---------------------------------------------------------------- 5. limite de importação
def csv_of_size(size: int) -> bytes:
    """CSV válido (1 pauta) completado com linhas em branco até `size` bytes."""
    head = "canal_slug,titulo\ncuriosidades,Pauta importada grande\n".encode("utf-8")
    return head + b"\n" * (size - len(head))


def test_csv_upload_at_limit_is_accepted(client, db):
    before = pautas(db)
    r = client.post("/pautas/import", files={"file": ("p.csv", csv_of_size(MAX_IMPORT_BYTES), "text/csv")})
    assert r.status_code == 303 and "err=" not in r.headers["location"]
    assert pautas(db) == before + 1


@pytest.mark.parametrize("size", [MAX_IMPORT_BYTES + 1, MAX_IMPORT_BYTES + 500_000])
def test_csv_upload_over_limit_is_rejected(client, db, size):
    before = pautas(db)
    r = client.post("/pautas/import", files={"file": ("p.csv", csv_of_size(size), "text/csv")})
    if r.status_code == 303:  # dentro da margem do corpo: rejeitado pela rota
        assert "err=" in r.headers["location"] and "2+MB" in r.headers["location"]
    else:  # muito acima: rejeitado antes de ler o corpo inteiro
        assert r.status_code == 413 and "limite de importação é 2 MB" in r.text
    assert pautas(db) == before


def _hooks_json(size: int) -> str:
    base = '{"hooks":[{"text":"Você sabia que isto cabe no limite?","structure":"pergunta"}]}'
    return base[:-1] + " " * (size - len(base.encode("utf-8"))) + "}"


def test_json_import_at_limit_is_accepted_and_over_limit_rejected(client, db):
    client.post("/pautas/new", data=new_pauta("Pauta para ganchos"))
    pid = db.scalar(select(Pauta.id).where(Pauta.title == "Pauta para ganchos"))
    hooks = lambda: db.scalar(select(func.count()).select_from(Hook).where(Hook.pauta_id == pid))  # noqa: E731
    db.expire_all()
    ok = client.post(f"/pautas/{pid}/hooks/import", data={"payload": _hooks_json(MAX_IMPORT_BYTES)})
    assert ok.status_code == 303 and "err=" not in ok.headers["location"]
    db.expire_all()
    assert hooks() == 1
    over = client.post(f"/pautas/{pid}/hooks/import", data={"payload": _hooks_json(MAX_IMPORT_BYTES + 1)})
    assert over.status_code == 303 and "err=" in over.headers["location"]
    db.expire_all()
    assert hooks() == 1
    r = client.post(f"/pautas/{pid}/scripts/import", data={"preset": "short_60", "payload": "x" * (MAX_IMPORT_BYTES + 1)})
    assert r.status_code == 303 and "JSON+grande+demais" in r.headers["location"]


def asgi_call(app, method, path, headers, chunks=(), counter=None):
    """Chama a aplicação ASGI diretamente, contando quantas vezes o corpo foi lido."""
    messages = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1} for i, c in enumerate(chunks)]
    sent = []
    counter = counter if counter is not None else {"reads": 0}

    async def receive():
        counter["reads"] += 1
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": headers,
             "client": ("127.0.0.1", 50000), "server": ("127.0.0.1", 8000)}
    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    return start["status"], dict(start["headers"]), counter


LOCAL = [(b"host", b"127.0.0.1:8000"), (b"origin", b"http://127.0.0.1:8000")]


def session_cookie(token: str) -> list[tuple[bytes, bytes]]:
    return [(b"cookie", f"dml_session={token}".encode("ascii"))]


def test_declared_oversized_body_is_rejected_without_reading_it(app, auth_token):
    headers = LOCAL + session_cookie(auth_token) + [(b"content-type", b"multipart/form-data; boundary=x"),
                                                     (b"content-length", b"999999999")]
    status, _, counter = asgi_call(app, "POST", "/pautas/import", headers, chunks=[b"x" * 1024] * 10)
    assert status == 413 and counter["reads"] == 0


def test_streamed_oversized_body_stops_reading_after_limit(app, auth_token):
    chunk = b"x" * (256 * 1024)
    chunks = [chunk] * 40  # 10 MB sem Content-Length
    headers = LOCAL + session_cookie(auth_token) + [(b"content-type", b"multipart/form-data; boundary=x")]
    status, _, counter = asgi_call(app, "POST", "/pautas/import", headers, chunks=chunks)
    limit_chunks = (MAX_IMPORT_BYTES + 64 * 1024) // len(chunk) + 1
    assert status == 413 and counter["reads"] <= limit_chunks < len(chunks)


def test_upload_without_login_is_redirected_without_reading_body(app):
    """Etapa 3.3: sem sessão, a importação nem chega a ler o corpo."""
    chunks = [b"x" * 1024] * 10
    headers = LOCAL + [(b"content-type", b"multipart/form-data; boundary=x")]
    status, sent_headers, counter = asgi_call(app, "POST", "/pautas/import", headers, chunks=chunks)
    assert status == 303 and sent_headers[b"location"] == b"/login" and counter["reads"] == 0


# ---------------------------------------------------------------- 6. banco de dados
def test_database_backup_and_restore_reject_foreign_origin(client, bare, db, settings):
    evil = {"Origin": "http://evil.example"}
    r = bare.post("/database/backup", data={"rotulo": "ataque"}, headers=evil)
    assert r.status_code == 403
    assert bk.list_backups(settings.backup_dir) == [], "nenhum backup criado"
    r = bare.post("/database/backup", data={"destino": str(settings.backup_dir.parent / "fora")}, headers=evil)
    assert r.status_code == 403 and not (settings.backup_dir.parent / "fora").exists()

    assert client.post("/database/backup", data={"rotulo": "legitimo"}).status_code == 303
    [b] = bk.list_backups(settings.backup_dir)
    client.post("/pautas/new", data=new_pauta("Criada depois do backup"))
    before = pautas(db)
    r = bare.post("/database/restore", data={"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"},
                  headers=evil)
    assert r.status_code == 403
    assert pautas(db) == before, "restauração não executada"
    assert [x.name for x in bk.list_backups(settings.backup_dir)] == [b.name], "nem backup prévio foi criado"


def test_accented_json_near_limit_fits_form_encoding(client, db):
    """'ç' ocupa 2 bytes em UTF-8 e 6 no formulário (%C3%A7): o pior caso cabe no limite do corpo."""
    client.post("/pautas/new", data=new_pauta("Pauta acentuada"))
    pid = db.scalar(select(Pauta.id).where(Pauta.title == "Pauta acentuada"))
    base = '{"hooks":[{"text":"Ação: você sabia?","structure":"pergunta"}],"x":""}'
    filler = "ç" * ((MAX_IMPORT_BYTES - len(base.encode("utf-8"))) // 2)
    payload = base[:-2] + filler + '"}'
    assert MAX_IMPORT_BYTES - 2 < len(payload.encode("utf-8")) <= MAX_IMPORT_BYTES
    r = client.post(f"/pautas/{pid}/hooks/import", data={"payload": payload})
    assert r.status_code == 303 and "err=" not in r.headers["location"], r.headers.get("location")
