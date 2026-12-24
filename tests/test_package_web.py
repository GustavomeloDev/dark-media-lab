"""Pacote JSON: tela, prévia, gravação, limites e o fluxo humano que vem depois."""
import html
import json
import re

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.auth import csrf
from app.models import CalendarEntry, Channel, Opportunity, Pauta
from app.security import MAX_IMPORT_BYTES, form_part_limit
from app.services import package as pk

from .conftest import make_client
from .test_package import BIBLE, EXAMPLE, dumps, make_opp, pack, snapshot
from .test_publish_kit import Page
from .test_web_flow import bible, flash, loc

URL = "/pautas/pacote"


def send(client, payload=None, acao="previa", canal=BIBLE, **extra):
    payload = payload if isinstance(payload, str) else dumps(payload or EXAMPLE)
    return client.post(URL, data={"payload": payload, "acao": acao, "canal": canal, "duracao": "15-30s", **extra})


def content(app) -> dict:
    """Tudo no banco, menos o horário de último uso da sessão (login)."""
    return {k: v for k, v in snapshot(app).items() if k != "sessions"}


# ---------------------------------------------------------------- rota
def test_path_is_not_captured_by_the_integer_route(app, client):
    r = client.get(URL)
    assert r.status_code == 200 and "Importar pacote</h1>" in r.text
    assert send(client).status_code == 200  # POST também existe em /pautas/{pid}
    owners = [route.endpoint.__module__ for route in _routes(app) if route.path_regex.match(URL)]
    assert owners[0] == "app.web.routes.package"
    # as rotas com número continuam no lugar, e um texto qualquer continua inválido
    assert client.get("/pautas/999").status_code == 404 and client.get("/pautas/pacotes").status_code == 422


def _routes(app):
    from fastapi.routing import iter_route_contexts
    return [c.original_route for c in iter_route_contexts(app.routes) if isinstance(c.original_route, APIRoute)]


def test_requires_login_and_csrf(app, anon, auth_token):
    r = anon.get(URL)
    assert r.status_code == 303 and loc(r) == "/login"
    before = content(app)
    raw = make_client(app, auth_token, auto_csrf=False)
    for acao in ("previa", "gravar"):
        assert loc(anon.post(URL, data={"payload": dumps(EXAMPLE), "acao": acao})) == "/login"
        r = raw.post(URL, data={"payload": dumps(EXAMPLE), "acao": acao, "canal": BIBLE})
        assert r.status_code == 403
    assert content(app) == before


def test_links_to_the_screen(client, db):
    assert f'href="{URL}"' in client.get("/pautas").text
    o = make_opp(db)
    link = f'href="{URL}?oportunidade={o.id}"'
    assert link in client.get(f"/opportunities/{o.id}").text
    o.status = "descartada"
    db.commit()
    assert link not in client.get(f"/opportunities/{o.id}").text


# ---------------------------------------------------------------- prompt
def test_prompt_follows_channel_duration_and_theme(client):
    page = client.get(URL, params={"canal": "corinthians", "duracao": "30-45s", "tema": 'O "dérbi" </textarea>'}).text
    prompt = Page(page).by_id["package-prompt"]["text"]
    assert "CANAL: Corinthians" in prompt and '"preset": "30-45s"' in prompt and 'TEMA: O "dérbi" </textarea>' in prompt
    assert 'data-copy="#package-prompt"' in page
    assert client.get(URL, params={"canal": "nao-existe", "duracao": "x", "oportunidade": "²"}).status_code == 422


def test_inactive_channels_are_not_offered(client, db):
    for ch in db.scalars(select(Channel)):
        ch.active = ch.slug == "corinthians"
    db.commit()
    page = client.get(URL, params={"canal": BIBLE}).text
    assert f'value="{BIBLE}"' not in page and "CANAL: Corinthians" in page
    db.scalar(select(Channel).where(Channel.slug == "corinthians")).active = False
    db.commit()
    assert "Nenhum canal ativo" in client.get(URL).text


# ---------------------------------------------------------------- prévia
def test_preview_writes_nothing_and_shows_the_excerpt_beside_the_link(app, client):
    before = content(app)
    r = send(client)
    assert r.status_code == 200 and content(app) == before
    page = html.unescape(r.text)
    assert "Prévia: ainda não foi gravado" in page and "Gravar pacote" in page
    row = re.search(r"<tr><td>Jonas embarcou em Jope.*?</tr>", page, re.DOTALL).group(0)
    assert 'href="https://example.com/troque-pelo-link-que-voce-abriu"' in row
    assert "“EXEMPLO: cole aqui o trecho literal de Jonas 1:3”" in row and "Trecho informado pela IA, conferir" in page
    assert "entra como rascunho" in page and "não verificadas" in page


def test_unknown_action_only_previews(app, client):
    before = content(app)
    for acao in ("", "GRAVAR", "salvar"):
        assert "Prévia: ainda não foi gravado" in send(client, acao=acao).text
    assert content(app) == before


def test_preview_form_carries_exactly_what_was_previewed(app, client, auth_token):
    page = send(client, pack("pauta.title", "É só um <teste> & “aspas”")).text
    form = next(f for f in re.findall(r"<form method=\"post\".*?</form>", page, re.DOTALL) if 'value="gravar"' in f)
    fields = {n: html.unescape(v) for n, v in re.findall(r'name="(\w+)" value="([^"]*)"', form)}
    payload = html.unescape(re.search(r"<textarea[^>]*>(.*?)</textarea>", form, re.DOTALL).group(1))
    assert fields[csrf.FIELD] == csrf.token_for(auth_token) and fields["canal"] == BIBLE
    r = make_client(app, auth_token, auto_csrf=False).post(URL, data={**fields, "payload": payload})
    assert r.status_code == 303 and "É só um &lt;teste&gt; &amp; “aspas”</h1>" in client.get(loc(r)).text


def test_malicious_text_is_escaped(client):
    evil = "<script>alert(1)</script>"
    data = pack("claims.0.text", evil)
    data["claims"][0]["excerpt"] = data["sources"][0]["title"] = data["hooks"][0]["text"] = evil
    data["script"]["scenes"][0]["narration"] = "</textarea>" + evil
    r = send(client, data)
    assert r.status_code == 200 and evil not in r.text and "&lt;script&gt;" in r.text
    assert evil not in send(client, pack(evil, 1)).text  # nome de campo desconhecido, na mensagem de erro


# ---------------------------------------------------------------- erros
def test_error_keeps_the_pasted_json_and_lists_every_problem(app, client):
    before = content(app)
    data = pack("claims.0.source", "f9")
    data["hooks"][0]["selected"] = False
    for acao in ("previa", "gravar"):
        r = send(client, data, acao)
        page = html.unescape(r.text)
        assert r.status_code == 422 and "Nada foi gravado." in page and "Gravar pacote</button>" not in page
        assert "claims (1º item) › source: a fonte “f9” não existe" in page and "hooks: marque exatamente um" in page
        assert dumps(data) in page
    assert content(app) == before


@pytest.mark.parametrize("acao", ["previa", "gravar"])
def test_channel_of_the_json_must_be_the_one_on_the_screen(app, client, acao):
    before = content(app)
    r = send(client, acao=acao, canal="corinthians")
    assert r.status_code == 422 and "mas o canal escolhido na tela é “corinthians”" in r.text
    assert send(client, acao=acao, canal="").status_code == 422
    assert content(app) == before


@pytest.mark.parametrize("acao", ["previa", "gravar"])
def test_duplicate_shows_a_link_to_the_existing_pauta(client, acao):
    pid = loc(send(client, acao="gravar"))
    r = send(client, pack("pauta.title", EXAMPLE["pauta"]["title"].upper()), acao)  # ex.: duplo clique em Gravar
    assert r.status_code == 422 and f'<a href="{pid}">Abrir a pauta existente' in r.text


def test_database_error_is_reported_without_details(app, client, monkeypatch):
    before = content(app)

    def fail(*a, **k):
        raise OperationalError("INSERT segredo", {}, Exception("database is locked"))
    monkeypatch.setattr(pk, "stage_script", fail)
    r = send(client, acao="gravar")
    assert r.status_code == 500 and "nada foi gravado" in r.text and "locked" not in r.text
    assert "O detalhe que quase todo mundo erra" in r.text and content(app) == before


# ---------------------------------------------------------------- limite de 2 MB
def of_size(size: int) -> str:
    """Pacote válido com exatamente `size` bytes em UTF-8 (com acentos, que ocupam 2 bytes)."""
    base = len(dumps(pack("pauta.notes", "")).encode("utf-8"))
    n = size - base
    out = dumps(pack("pauta.notes", "ç" * (n // 2) + "x" * (n % 2)))
    assert len(out.encode("utf-8")) == size
    return out


@pytest.mark.parametrize("acao", ["previa", "gravar"])
def test_two_megabyte_limit_applies_to_preview_and_save(app, client, acao):
    before = content(app)
    r = send(client, of_size(MAX_IMPORT_BYTES + 1), acao)
    assert r.status_code == 413 and "limite de importação é 2 MB" in r.text and content(app) == before
    r = send(client, of_size(MAX_IMPORT_BYTES), acao)
    assert r.status_code == (200 if acao == "previa" else 303)
    # muito acima: o middleware recusa antes de ler o formulário
    r = send(client, "x" * (3 * MAX_IMPORT_BYTES + 200_000), acao)
    assert r.status_code == 413 and "Arquivo grande demais" in r.text


def test_field_limit_is_raised_only_for_the_exact_path():
    assert form_part_limit(URL) == form_part_limit("/pautas/import") == 3 * MAX_IMPORT_BYTES
    for other in ("/pautas/pacotes", "/pautas/pacote/x", "/pautas/1", "/x/pautas/pacote"):
        assert form_part_limit(other) == 1024 * 1024


# ---------------------------------------------------------------- oportunidade
def test_from_opportunity_uses_its_data_and_channel(client, db):
    o = make_opp(db)
    page = client.get(URL, params={"oportunidade": o.id, "canal": "corinthians"}).text
    assert "CANAL: Bíblia" in page and "Gancho do radar" in page and f'name="oportunidade" value="{o.id}"' in page
    r = send(client, oportunidade=str(o.id))
    assert "Gancho do radar <span" in r.text and r.text.count("da oportunidade</span>") == 1
    assert f"oportunidade #{o.id}: Jonas" in r.text
    r = send(client, acao="gravar", oportunidade=str(o.id))
    assert r.status_code == 303
    db.expire_all()
    assert db.get(Opportunity, o.id).status == "virou_pauta"
    assert db.scalar(select(Pauta)).opportunity_id == o.id
    for acao in ("previa", "gravar"):
        r = send(client, pack("pauta.title", "Outro"), acao, oportunidade=str(o.id))
        assert r.status_code == 422 and "já virou pauta" in r.text and "Abrir a pauta #" in r.text


@pytest.mark.parametrize("value", ["0", "-1", "abc", "9" * 30, "999"])
def test_invalid_opportunity_never_becomes_a_package_without_it(app, client, value):
    before = content(app)
    assert client.get(URL, params={"oportunidade": value}).status_code == 422
    r = send(client, acao="gravar", oportunidade=value)
    assert r.status_code == 422 and "não existe" in r.text and content(app) == before


# ---------------------------------------------------------------- fluxo humano depois do pacote
def test_saved_package_goes_through_the_current_human_flow(client, db):
    pid = int(loc(send(client, acao="gravar")).rsplit("/", 1)[1])
    page = client.get(f"/pautas/{pid}").text
    assert "0/3 verificadas" in page and "Trecho informado pela IA, conferir" in page and "Ganchos (2)" in page
    for url in (f"/pautas/{pid}/hooks", f"/pautas/{pid}/scripts/new", "/scripts", "/pautas/export.csv"):
        assert client.get(url).status_code == 200
    p = db.get(Pauta, pid)
    s = p.scripts[0]
    sid = s.id

    def approve():
        return client.post(f"/scripts/{sid}/status", data={"status": "aprovado", "approved_by": "Operador"})
    assert "afirmação(ões) ainda não verificada(s)" in flash(approve())[1]
    for c in p.claims:
        client.post(f"/claims/{c.id}/verify", data={"source_id": c.source_id or ""})
    db.expire_all()
    assert all(c.verified for c in db.get(Pauta, pid).claims)
    assert flash(approve())[0] and "aprovado" in client.get(f"/scripts/{sid}").text.lower()
    db.expire_all()
    assert db.get(Pauta, pid).scripts[0].status == "aprovado"

    r = client.post("/calendar/new", data={"pauta_id": pid, "script_id": sid, "platform": "youtube_shorts", "day": "2027-01-10"})
    entry = loc(r)
    kit = Page(client.get(entry).text)
    option = kit.options[str(sid)]
    assert option["data-title"] == EXAMPLE["script"]["title"] and "#Curiosidades" in option["data-caption"]
    assert "título" in flash(client.post(f"{entry}/status", data={"status": "aprovado"}))[1].lower()
    client.post(entry, data={"platform": "youtube_shorts", "day": "2027-01-10", "hour": "12:00", "script_id": sid,
                             "platform_title": option["data-title"], "platform_caption": option["data-caption"]})
    kit = Page(client.get(entry).text)
    assert kit.by_id["copy-title"]["text"] == EXAMPLE["script"]["title"]
    assert kit.by_id["copy-comment"]["text"] == EXAMPLE["script"]["pinned_comment"]
    assert flash(client.post(f"{entry}/status", data={"status": "aprovado"}))[0] == "Status: aprovado."
    r = client.post(f"{entry}/status", data={"status": "publicado", "published_url": "https://youtube.com/shorts/x"})
    assert flash(r)[0] == "Status: publicado."
    db.expire_all()
    assert db.scalar(select(CalendarEntry)).status == "publicado" and db.get(Pauta, pid).status == "publicada"


def test_deleting_the_pauta_removes_the_whole_package(app, client):
    before = {k: v for k, v in content(app).items() if k != "run_logs"}
    pid = loc(send(client, acao="gravar"))
    assert client.post(f"{pid}/delete").status_code == 303
    assert {k: v for k, v in content(app).items() if k != "run_logs"} == before


def test_example_in_the_docs_is_what_the_screen_accepts(client, db):
    assert bible(db).slug == json.loads(dumps(EXAMPLE))["channel"] and send(client).status_code == 200
