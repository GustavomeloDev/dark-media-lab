"""Etapa 3.4: token CSRF.

Isenção única e exata: o formulário/rota POST /login (ainda sem sessão; protegido por Host e
Origin/Referer). Os testes abaixo falham se surgir outra exceção.
"""
import logging
import re
import sqlite3
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI, Request
from fastapi.routing import APIRoute, iter_route_contexts
from sqlalchemy import func, select
from starlette.responses import PlainTextResponse
from starlette.routing import Mount
from starlette.staticfiles import StaticFiles

from app.auth import csrf
from app.auth.sessions import COOKIE_NAME, SessionPolicy, resolve_session
from app.dbtools import backup as bk
from app.models import CalendarEntry, Channel, Hook, Opportunity, Pauta, Script, TrendSignal
from app.web.deps import form_data

from .conftest import TEST_USER, add_user, make_client, open_session
from .test_security import _hooks_json, csv_of_size

TEMPLATES = Path(__file__).resolve().parent.parent / "app" / "web" / "templates"
LOGIN_EXEMPTION = ("login.html", "/login")
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
POST_ROUTES_IN_3_4 = 42  # inventário da Etapa 3.4; só pode crescer


def norm(path: str) -> str:
    """'/pautas/12/hooks' e '/pautas/{pid}/hooks' -> '/pautas/{}/hooks'."""
    return re.sub(r"\{[^}]+\}|(?<=/)\d+(?=/|$)", "{}", path.split("?")[0])


# ---------------------------------------------------------------- formulários (estático)
FORM_RX = re.compile(r"<form\b([^>]*)>(.*?)</form>", re.S | re.I)


def post_forms_in_templates():
    for f in sorted(TEMPLATES.glob("*.html")):
        for m in FORM_RX.finditer(f.read_text(encoding="utf-8")):
            attrs, body = m.group(1), m.group(2)
            if re.search(r'\bmethod\s*=\s*"?post"?', attrs, re.I):
                action = re.search(r'\baction\s*=\s*"([^"]*)"', attrs)
                yield f.name, action.group(1) if action else "", body


def test_every_post_form_in_templates_has_the_token_except_login():
    forms = list(post_forms_in_templates())
    assert len(forms) >= 39
    without = [(name, action) for name, action, body in forms if "csrf_input(request)" not in body]
    assert without == [LOGIN_EXEMPTION], "só o formulário de login pode ficar sem token"


def test_template_check_detects_a_form_without_token(tmp_path):
    """Prova de que o teste acima falha se um formulário novo ficar sem token."""
    for f in TEMPLATES.glob("*.html"):
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "novo.html").write_text('<form method="post" action="/x"><button>ok</button></form>',
                                        encoding="utf-8")
    globals()["TEMPLATES"], old = tmp_path, TEMPLATES
    try:
        with pytest.raises(AssertionError, match="só o formulário de login"):
            test_every_post_form_in_templates_has_the_token_except_login()
    finally:
        globals()["TEMPLATES"] = old


# ---------------------------------------------------------------- formulários (páginas)
class FormParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms, self.current = [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.current = {"method": (a.get("method") or "get").lower(), "action": a.get("action") or "",
                            "tokens": [], "formactions": []}
            self.forms.append(self.current)
        elif self.current is not None and tag == "input" and a.get("name") == csrf.FIELD:
            self.current["tokens"].append((a.get("value"), a.get("type"), a.get("autocomplete")))
        elif self.current is not None and a.get("formaction"):
            self.current["formactions"].append(a["formaction"])

    def handle_endtag(self, tag):
        if tag == "form":
            self.current = None


def post_routes(app) -> list[tuple[str, str, object]]:
    """(método, caminho, contexto) de TODAS as rotas que alteram estado, inclusive as que
    ficam dentro de grupos (_IncludedRouter) do FastAPI."""
    found = []
    for ctx in iter_route_contexts(app.routes):
        for method in sorted((getattr(ctx, "methods", None) or set()) & UNSAFE):
            found.append((method, ctx.path, ctx))
    return found


def build_data(client, db):
    """Cria um registro de cada tipo, para que todas as telas mostrem seus formulários."""
    ch = db.scalar(select(Channel).where(Channel.slug == "biblia-fe-misterios"))
    assert client.post("/radar/collect", data={"sources": ["google_trends"]}).status_code == 303
    r = client.post("/pautas/new", data={"channel_id": ch.id, "title": "Pauta CSRF", "format": "short_narrado"})
    pid = int(r.headers["location"].split("?")[0].rsplit("/", 1)[1])
    client.post(f"/pautas/{pid}/sources", data={"title": "Fonte", "kind": "escritura", "url": ""})
    client.post(f"/pautas/{pid}/claims", data={"text": "Afirmação", "kind": "fato"})
    client.post(f"/pautas/{pid}/hooks/template", data={"tema": "tema"})
    client.post(f"/pautas/{pid}/scripts/template", data={"preset": "30-45s"})
    client.post("/opportunities/new", data={"channel_id": ch.id, "subject": "Oportunidade CSRF", "urgency": "alta",
                                            "competition": "baixa", "growth_potential": "alta",
                                            "format": "short_narrado"})
    client.post("/calendar/new", data={"pauta_id": pid, "platform": "tiktok", "day": "2027-01-10"})
    client.post("/database/backup", data={"rotulo": "csrf"})
    db.expire_all()
    ids = {"pid": pid, "sid": db.scalar(select(Script.id)), "oid": db.scalar(select(Opportunity.id)),
           "eid": db.scalar(select(CalendarEntry.id)), "cid": ch.id, "hid": db.scalar(select(Hook.id)),
           "sig": db.scalar(select(TrendSignal.id).where(TrendSignal.status == "novo"))}
    assert all(ids.values()), ids
    return ids


def pages(ids, backup_name):
    return ["/", "/radar", "/opportunities", "/opportunities/new", f"/opportunities/{ids['oid']}", "/pautas",
            "/pautas/new", "/pautas/pacote", f"/pautas/{ids['pid']}", f"/pautas/{ids['pid']}/hooks", "/hooks", "/scripts",
            f"/pautas/{ids['pid']}/scripts/new", f"/scripts/{ids['sid']}", "/calendar?month=2027-01",
            f"/calendar/{ids['eid']}", "/channels", "/channels/new", f"/channels/{ids['cid']}", "/settings",
            "/database", f"/database/restore?name={backup_name}", "/nao-existe"]


def test_every_post_form_rendered_carries_this_sessions_token_and_covers_every_route(app, client, db,
                                                                                      auth_token, settings):
    ids = build_data(client, db)
    [b] = bk.list_backups(settings.backup_dir)
    expected = csrf.token_for(auth_token)
    app.state.settings.llm_provider = "anthropic"  # só para exibir os formulários de IA (nenhuma chamada é feita)
    targets = set()
    for url in pages(ids, b.name):
        r = client.get(url)
        assert r.status_code in (200, 404), url
        parser = FormParser()
        parser.feed(r.text)
        for form in parser.forms:
            if form["method"] != "post":
                assert form["tokens"] == [], (url, form)  # filtros GET não levam token (iria para a URL)
                continue
            assert form["tokens"] == [(expected, "hidden", "off")], (url, form["action"])
            targets |= {norm(form["action"])} | {norm(a) for a in form["formactions"]}
    routes = {norm(path) for method, path, _ in post_routes(app)}
    # Inventário sem divergência: toda rota POST tem formulário e todo formulário tem rota
    # (exceto /login, que não aparece para quem já está logado).
    assert routes - targets == {"/login"}
    assert targets - routes == set()


def test_login_form_has_no_token(anon):
    parser = FormParser()
    parser.feed(anon.get("/login").text)
    [form] = parser.forms
    assert form["action"] == "/login" and form["tokens"] == []


def test_csrf_token_is_derived_from_session_and_kept_out_of_repr(app, auth_token):
    t = csrf.token_for(auth_token)
    assert len(t) == 43 and re.fullmatch(r"[A-Za-z0-9_-]{43}", t) and auth_token not in t
    assert csrf.token_for(auth_token) == t and csrf.token_for(auth_token[:-1] + "x") != t
    with app.state.db.SessionLocal() as s:
        user = resolve_session(s, auth_token, app.state.clock(), SessionPolicy.from_settings(app.state.settings))
    assert user.csrf_token == t and t not in repr(user)


def test_cookie_name_is_the_session_cookie():
    assert COOKIE_NAME == "dml_session" and csrf.FIELD == "csrf_token"


def test_route_inventory_has_at_least_the_42_post_routes(app):
    # app.routes tem grupos (_IncludedRouter): olhar só o primeiro nível não encontra as rotas,
    # por isso post_routes desce nos grupos. Esta asserção prova que a busca rasa não bastaria.
    shallow = [r for r in app.routes if isinstance(r, APIRoute) and "POST" in r.methods]
    assert len(shallow) < POST_ROUTES_IN_3_4
    found = post_routes(app)
    assert len([m for m, _, _ in found if m == "POST"]) >= POST_ROUTES_IN_3_4
    assert all(m == "POST" for m, _, _ in found), "PUT/PATCH/DELETE ainda não existem"


# ================================================================ validação (commit 2)





def _calls(dependant):
    stack = [dependant]
    while stack:
        d = stack.pop()
        yield d.call
        stack.extend(d.dependencies)


def unprotected_routes(app) -> list[str]:
    """Rotas que alteram estado sem a dependência require_csrf (percorre os grupos internos
    do FastAPI). Um Mount só é aceito se for o /static (arquivos, só leitura)."""
    problems = []
    for ctx in iter_route_contexts(app.routes):
        route = ctx.original_route
        if isinstance(route, Mount):
            if not (route.path == "/static" and isinstance(route.app, StaticFiles)):
                problems.append(f"Mount {route.path}")
            continue
        unsafe = (getattr(ctx, "methods", None) or set()) & UNSAFE
        if not unsafe:
            continue
        dependant = getattr(ctx, "dependant", None)
        if dependant is None or csrf.require_csrf not in set(_calls(dependant)):
            problems.append(f"{sorted(unsafe)} {ctx.path}")
    return problems


def test_all_state_changing_routes_are_protected_and_the_only_exemption_is_login(app):
    assert unprotected_routes(app) == []
    assert csrf.EXEMPT == frozenset({("POST", "/login")})
    posts = [p for m, p, _ in post_routes(app) if m == "POST"]
    assert len(posts) >= POST_ROUTES_IN_3_4 and "/login" in posts


def test_route_check_detects_unprotected_routes(app):
    """Prova: rotas que escapam da dependência global são apontadas pelo teste acima."""
    def endpoint(request):
        return PlainTextResponse("executou")
    app.router.routes.append(APIRoute("/sem-csrf", lambda: "executou", methods=["POST"]))
    app.router.add_route("/starlette-post", endpoint, methods=["POST"])
    sub = FastAPI()

    @sub.post("/x")
    def x():
        return "executou"
    app.router.routes.append(Mount("/sub", app=sub))
    assert sorted(unprotected_routes(app)) == ["Mount /sub", "['POST'] /sem-csrf", "['POST'] /starlette-post"]


def test_routes_added_later_are_born_protected(app, auth_token):
    router = APIRouter()

    @router.post("/nova-rota")
    def nova():
        return "executou"
    app.include_router(router)
    app.router.add_api_route("/rota-put", lambda: "executou", methods=["PUT"])
    assert unprotected_routes(app) == []
    raw, auto = make_client(app, auth_token, auto_csrf=False), make_client(app, auth_token)
    for method, path in [("POST", "/nova-rota"), ("PUT", "/rota-put")]:
        r = raw.request(method, path, data={"x": "1"})
        assert r.status_code == 403 and "executou" not in r.text
        assert auto.request(method, path, data={"x": "1"}).text == '"executou"'


def snapshot(settings) -> dict:
    """Todas as tabelas, menos sessions (o último uso pode mudar a cada requisição)."""
    con = sqlite3.connect(settings.database_url.removeprefix("sqlite:///"))
    try:
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                            "AND name NOT LIKE 'sqlite_%' AND name != 'sessions'")]
        data = {t: con.execute(f'SELECT * FROM "{t}" ORDER BY rowid').fetchall() for t in tables}
    finally:
        con.close()
    data["_backups"] = sorted(p.name for p in settings.backup_dir.glob("*")) if settings.backup_dir.exists() else []
    return data


def test_every_post_route_without_token_is_refused_and_changes_nothing(app, client, db, auth_token, settings):
    build_data(client, db)
    raw = make_client(app, auth_token, auto_csrf=False)
    before = snapshot(settings)
    checked = 0
    for method, path, _ in post_routes(app):
        if (method, path) in csrf.EXEMPT:
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        r = raw.request(method, url, data={"title": "Não pode", "rotulo": "x", "confirmacao": "RESTAURAR",
                                           "entendo": "1", "status": "aprovado", "text": "x"})
        assert r.status_code == 403, (method, url, r.status_code)
        assert csrf.REFUSED in r.text.replace("&#39;", "'") or "Envio recusado" in r.text
        checked += 1
    assert checked >= POST_ROUTES_IN_3_4 - 1
    assert snapshot(settings) == before
    assert make_client(app, auth_token).get("/").status_code == 200, "logout sem token não encerrou a sessão"


def new_pauta(client, **extra):
    return client.post("/pautas/new", data={"channel_id": "1", "title": "Pauta via CSRF", "format": "short_narrado",
                                            **extra})


def pautas(app) -> int:
    with app.state.db.SessionLocal() as s:
        return s.scalar(select(func.count()).select_from(Pauta))


@pytest.mark.parametrize("value", [None, "", "x", "a" * 43, "ção" * 15, "token-certo-duplicado"])
def test_missing_or_invalid_token_is_refused(app, auth_token, value):
    raw = make_client(app, auth_token, auto_csrf=False)
    good = csrf.token_for(auth_token)
    if value is None:
        data = {}
    elif value == "token-certo-duplicado":
        data = {csrf.FIELD: [good, good]}
    else:
        data = {csrf.FIELD: value}
    r = new_pauta(raw, **data)
    assert r.status_code == 403 and pautas(app) == 0
    assert new_pauta(raw, **{csrf.FIELD: good}).status_code == 303 and pautas(app) == 1


def test_token_of_another_session_is_refused(app, user_b):
    a, b = user_b
    raw = make_client(app, b, auto_csrf=False)
    assert new_pauta(raw, **{csrf.FIELD: csrf.token_for(a)}).status_code == 403 and pautas(app) == 0
    assert new_pauta(raw, **{csrf.FIELD: csrf.token_for(b)}).status_code == 303


@pytest.fixture
def user_b(app, auth_token):
    """Duas sessões válidas do mesmo usuário (ex.: dois navegadores)."""
    return auth_token, open_session(app)


def test_token_after_logout_stops_working(app, auth_token):
    old = csrf.token_for(auth_token)
    assert make_client(app, auth_token).post("/logout").status_code == 303
    # cookie e token antigos: a sessão acabou -> login, sem executar nada
    r = new_pauta(make_client(app, auth_token, auto_csrf=False), **{csrf.FIELD: old})
    assert r.status_code == 303 and r.headers["location"].startswith("/login") and pautas(app) == 0
    # nova sessão + token antigo (aba aberta antes do logout): 403
    raw = make_client(app, open_session(app), auto_csrf=False)
    assert new_pauta(raw, **{csrf.FIELD: old}).status_code == 403 and pautas(app) == 0


def test_logout_requires_the_token(app, auth_token):
    raw = make_client(app, auth_token, auto_csrf=False)
    r = raw.post("/logout")
    assert r.status_code == 403 and "set-cookie" not in r.headers
    assert raw.get("/").status_code == 200, "sessão continua válida"
    r = raw.post("/logout", data={csrf.FIELD: csrf.token_for(auth_token)})
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert raw.get("/").status_code == 303


def test_login_is_exempt_but_still_needs_same_origin(app, test_password, test_password_hash):
    add_user(app, test_password_hash)
    anon = make_client(app, auto_csrf=False)
    r = anon.post("/login", data={"username": TEST_USER, "password": test_password})
    assert r.status_code == 303 and COOKIE_NAME in anon.cookies
    evil = make_client(app, origin=False, auto_csrf=False)
    r = evil.post("/login", data={"username": TEST_USER, "password": test_password},
                  headers={"Origin": "http://evil.example"})
    assert r.status_code == 403 and COOKIE_NAME not in evil.cookies
    r = evil.post("/login", data={"username": TEST_USER, "password": test_password}, headers={"Host": "evil.example"})
    assert r.status_code == 400


def test_exemption_is_exact(app, auth_token):
    raw = make_client(app, auth_token, auto_csrf=False)
    for path in ["/login/", "/LOGIN", "/login%2F", "//login"]:
        r = raw.post(path, data={"username": "x", "password": "y"})
        # 307 é o redirect_slashes do Starlette (anterior à 3.4): só aponta para o próprio /login,
        # sem executar rota nenhuma; o resto não casa com rota alguma.
        assert r.status_code in (403, 404, 405) or (r.status_code == 307 and r.headers["location"].endswith("/login")), \
            (path, r.status_code)
        assert COOKIE_NAME not in r.headers.get("set-cookie", "")
    # Isentar outro caminho faz o teste de rotas falhar.
    original = csrf.EXEMPT
    try:
        csrf.EXEMPT = original | {("POST", "/pautas/new")}
        with pytest.raises(AssertionError):
            test_all_state_changing_routes_are_protected_and_the_only_exemption_is_login(app)
    finally:
        csrf.EXEMPT = original


def test_csv_import_multipart_needs_the_token(app, auth_token):
    raw = make_client(app, auth_token, auto_csrf=False)
    csv = "canal_slug,titulo\ncuriosidades,Pauta do CSV\n".encode("utf-8")
    r = raw.post("/pautas/import", files={"file": ("p.csv", csv, "text/csv")})
    assert r.status_code == 403 and pautas(app) == 0
    r = raw.post("/pautas/import", files={"file": ("p.csv", csv, "text/csv")}, data={csrf.FIELD: csrf.token_for(auth_token)})
    assert r.status_code == 303 and pautas(app) == 1


@pytest.mark.parametrize("kind", ["hooks", "scripts"])
def test_json_import_between_1_and_2_mb_still_works_with_the_token(app, client, auth_token, kind):
    """O formulário é lido primeiro pela checagem CSRF: precisa usar o mesmo limite da rota."""
    assert new_pauta(client).status_code == 303
    payload = _hooks_json(1_500_000)  # acima do limite padrão do Starlette (1 MB por campo)
    data = {"payload": payload, "preset": "short_60"}
    raw = make_client(app, auth_token, auto_csrf=False)
    r = raw.post(f"/pautas/1/{kind}/import", data=data)
    assert r.status_code == 403
    r = raw.post(f"/pautas/1/{kind}/import", data={**data, csrf.FIELD: csrf.token_for(auth_token)})
    assert r.status_code == 303 and "grande+demais" not in r.headers["location"]
    assert "Envio recusado" not in r.text and r.status_code != 400


def test_body_limit_still_applies_before_the_token_check(app, auth_token):
    raw = make_client(app, auth_token, auto_csrf=False)
    r = raw.post("/pautas/import", files={"file": ("p.csv", csv_of_size(3 * 1024 * 1024), "text/csv")})
    assert r.status_code == 413


def test_restore_needs_the_token(app, client, auth_token, settings):
    assert client.post("/database/backup", data={"rotulo": "antes"}).status_code == 303
    [b] = bk.list_backups(settings.backup_dir)
    assert new_pauta(client).status_code == 303
    raw = make_client(app, auth_token, auto_csrf=False)
    form = {"name": b.name, "confirmacao": "RESTAURAR", "entendo": "1"}
    r = raw.post("/database/restore", data=form)
    assert r.status_code == 403 and pautas(app) == 1
    assert [x.name for x in bk.list_backups(settings.backup_dir)] == [b.name], "nem o backup prévio foi criado"
    r = raw.post("/database/restore", data={**form, csrf.FIELD: csrf.token_for(auth_token)})
    assert r.status_code == 303 and "ok=" in r.headers["location"] and pautas(app) == 0


def test_refusal_page_is_clear_and_does_not_echo_or_log_the_token(app, auth_token, settings, caplog):
    caplog.set_level(logging.DEBUG)
    raw = make_client(app, auth_token, auto_csrf=False)
    planted = "ValorPlantado" + "Z" * 30
    r = new_pauta(raw, **{csrf.FIELD: planted})
    assert r.status_code == 403 and r.headers.get("cache-control") == "no-store" and "location" not in r.headers
    text = r.text.replace("&#39;", "'")
    assert "Nada foi alterado" in text and "Volte à página anterior, confira os dados e envie de novo" in text
    assert "recarregue" not in text.lower() and "recarregar" not in text.lower()
    assert "data-history-back" in text and "<script" not in text.split("</head>")[1]
    good = csrf.token_for(auth_token)
    new_pauta(raw, **{csrf.FIELD: good})
    logs = caplog.text + "".join(p.read_text(encoding="utf-8") for p in settings.log_dir.glob("*.log*"))
    assert planted not in text and planted not in logs and good not in logs and auth_token not in logs
    assert "token CSRF inválido" in caplog.text


def test_form_data_never_hands_the_token_to_routes(app, client, auth_token):
    """O campo csrf_token não chega às rotas (ex.: não vira campo de roteiro ou canal)."""
    seen = {}

    @app.post("/eco")
    async def eco(request: Request):
        seen.update(await form_data(request))
        return "ok"
    assert client.post("/eco", data={"a": "1"}).status_code == 200
    assert seen == {"a": "1"}


# ================================================================ aviso de sessão encerrada (D3)
def ended_session(app) -> str:
    """Token de uma sessão que já terminou (revogada por logout)."""
    token = open_session(app)
    assert make_client(app, token).post("/logout").status_code == 303
    return token


NOTICE_GET = "Sua sessão terminou. Entre de novo para continuar."
NOTICE_ACTION = "Sua sessão terminou. Entre de novo; a última ação não foi executada."


def test_ended_session_on_get_says_only_that_the_session_ended(app, auth_token):
    c = make_client(app, ended_session(app), auto_csrf=False)
    r = c.get("/pautas?channel=1")
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=%2Fpautas%3Fchannel%3D1&aviso=sessao"
    page = make_client(app).get(r.headers["location"]).text
    assert NOTICE_GET in page and "não foi executada" not in page
    assert 'name="next" value="/pautas?channel=1"' in page


def test_ended_session_on_post_says_the_action_was_not_executed(app, auth_token):
    token = ended_session(app)
    c = make_client(app, token, auto_csrf=False)
    r = new_pauta(c, **{csrf.FIELD: csrf.token_for(token)})
    assert r.status_code == 303 and r.headers["location"] == "/login?aviso=sessao-acao" and pautas(app) == 0
    page = make_client(app).get(r.headers["location"]).text
    assert NOTICE_ACTION in page


def test_no_notice_without_a_previous_session_or_after_logout(app, anon):
    assert anon.get("/pautas").headers["location"] == "/login?next=%2Fpautas"
    assert anon.post("/pautas/new").headers["location"] == "/login"
    page = anon.get("/login").text
    assert "Sua sessão terminou" not in page and 'id="login-aviso"' not in page


@pytest.mark.parametrize("value", ["outra", "<script>alert(1)</script>", "Sua sessão foi hackeada", "SESSAO", ""])
def test_notice_text_never_comes_from_the_url(anon, value):
    r = anon.get("/login", params={"aviso": value})
    assert r.status_code == 200 and 'id="login-aviso"' not in r.text
    if value:
        assert value not in r.text and "alert(1)" not in r.text


def test_notice_is_hidden_when_a_login_error_is_shown(app, anon, test_password_hash):
    add_user(app, test_password_hash)
    r = anon.post("/login?aviso=sessao", data={"username": TEST_USER, "password": "errada"})
    assert r.status_code == 401 and 'id="login-erro"' in r.text and 'id="login-aviso"' not in r.text
