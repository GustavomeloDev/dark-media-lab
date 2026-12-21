"""Etapa 3.4: token CSRF.

Isenção única e exata: o formulário/rota POST /login (ainda sem sessão; protegido por Host e
Origin/Referer). Os testes abaixo falham se surgir outra exceção.
"""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.routing import iter_route_contexts
from sqlalchemy import select

from app.auth import csrf
from app.auth.sessions import COOKIE_NAME
from app.models import CalendarEntry, Channel, Hook, Opportunity, Script, TrendSignal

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
            "/pautas/new", f"/pautas/{ids['pid']}", f"/pautas/{ids['pid']}/hooks", "/hooks", "/scripts",
            f"/pautas/{ids['pid']}/scripts/new", f"/scripts/{ids['sid']}", "/calendar?month=2027-01",
            f"/calendar/{ids['eid']}", "/channels", "/channels/new", f"/channels/{ids['cid']}", "/settings",
            "/database", f"/database/restore?name={backup_name}", "/nao-existe"]


def test_every_post_form_rendered_carries_this_sessions_token_and_covers_every_route(app, client, db,
                                                                                      auth_token, settings):
    from app.dbtools import backup as bk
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
    from app.auth.sessions import SessionPolicy, resolve_session
    t = csrf.token_for(auth_token)
    assert len(t) == 43 and re.fullmatch(r"[A-Za-z0-9_-]{43}", t) and auth_token not in t
    assert csrf.token_for(auth_token) == t and csrf.token_for(auth_token[:-1] + "x") != t
    with app.state.db.SessionLocal() as s:
        user = resolve_session(s, auth_token, app.state.clock(), SessionPolicy.from_settings(app.state.settings))
    assert user.csrf_token == t and t not in repr(user)


def test_cookie_name_is_the_session_cookie():
    assert COOKIE_NAME == "dml_session" and csrf.FIELD == "csrf_token"


def test_route_inventory_has_at_least_the_42_post_routes(app):
    found = post_routes(app)
    assert len([m for m, _, _ in found if m == "POST"]) >= POST_ROUTES_IN_3_4
    assert all(m == "POST" for m, _, _ in found), "PUT/PATCH/DELETE ainda não existem"
