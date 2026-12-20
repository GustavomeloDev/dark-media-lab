import json
from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

from app.models import CalendarEntry, Channel, Claim, Hook, Opportunity, Pauta, Script, TrendSignal


def flash(resp):
    q = parse_qs(urlparse(resp.headers["location"]).query)
    return q.get("ok", [""])[0], q.get("err", [""])[0]


def loc(resp):
    return urlparse(resp.headers["location"]).path


def bible(db):
    return db.scalar(select(Channel).where(Channel.slug == "biblia-fe-misterios"))


def make_pauta(client, db, **extra):
    data = {"channel_id": bible(db).id, "title": "a história de Jonas", "angle": "A fuga antes do peixe",
            "key_facts": "Jonas foi enviado a Nínive (Jonas 1:2).\nEle embarcou para Társis (Jonas 1:3).",
            "format": "short_narrado", "status": "ideia", "priority": "2", **extra}
    r = client.post("/pautas/new", data=data)
    assert r.status_code == 303, r.text
    return int(loc(r).rsplit("/", 1)[1])


def test_all_pages_render(client):
    for url in ["/", "/radar", "/opportunities", "/opportunities/new", "/pautas", "/pautas/new", "/hooks",
                "/scripts", "/calendar", "/calendar?month=2027-02", "/channels", "/channels/new", "/settings"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/pautas/999").status_code == 404


def test_pauta_validation(client, db):
    r = client.post("/pautas/new", data={"channel_id": bible(db).id, "title": "x", "format": "nope"})
    assert flash(r)[1]


def test_full_production_flow_with_gates(client, db):
    pid = make_pauta(client, db)
    # ganchos por template
    r = client.post(f"/pautas/{pid}/hooks/template", data={"tema": "a história de Jonas",
                    "detalhe": "ele embarcou para o lado oposto", "virada": "uma tempestade muda tudo"})
    assert "10 rascunhos" in flash(r)[0]
    hook = db.scalar(select(Hook).where(Hook.pauta_id == pid, Hook.structure == "pergunta"))
    client.post(f"/hooks/{hook.id}/select")
    client.post(f"/hooks/{hook.id}/edit", data={"text": hook.text, **{f: "4" for f in Hook.RATING_FIELDS}})
    db.expire_all()
    assert db.get(Hook, hook.id).rating_total == 24 and db.get(Hook, hook.id).selected
    assert client.get("/hooks").status_code == 200

    # esqueleto de roteiro
    r = client.post(f"/pautas/{pid}/scripts/template", data={"preset": "30-45s"})
    sid = int(loc(r).rsplit("/", 1)[1])
    db.expire_all()
    script = db.get(Script, sid)
    assert script.scenes[0].narration == hook.text
    assert db.get(Pauta, pid).status == "roteiro"

    # aprovação bloqueada: sem fonte, marcadores pendentes, sem afirmações classificadas
    r = client.post(f"/scripts/{sid}/status", data={"status": "aprovado", "approved_by": "Editor"})
    err = flash(r)[1]
    assert "fonte" in err and "marcadores" in err and "classificar" in err

    # preencher cenas
    form = {"title": "A fuga de Jonas"}
    for sc in script.scenes:
        form[f"scene-{sc.id}-narration"] = f"Texto narrado da cena {sc.position} com palavras suficientes para o ritmo."
        form[f"scene-{sc.id}-retention_reason"] = "Nova informação."
    client.post(f"/scripts/{sid}", data=form)

    # fonte + afirmação; verificar exige fonte vinculada
    client.post(f"/pautas/{pid}/sources", data={"title": "Jonas 1:1-3 (NVI)", "kind": "escritura", "url": ""})
    r = client.post(f"/pautas/{pid}/sources", data={"title": "x", "kind": "escritura", "url": "ftp://bad"})
    assert flash(r)[1]
    db.expire_all()
    src = db.get(Pauta, pid).sources[0]
    client.post(f"/pautas/{pid}/claims", data={"text": "Jonas embarcou para Társis.", "kind": "texto_biblico"})
    claim = db.scalar(select(Claim).where(Claim.pauta_id == pid))
    r = client.post(f"/claims/{claim.id}/verify", data={"source_id": ""})
    assert "vincule uma fonte" in flash(r)[1]
    client.post(f"/claims/{claim.id}/verify", data={"source_id": str(src.id)})

    # aprovação exige nome
    r = client.post(f"/scripts/{sid}/status", data={"status": "aprovado", "approved_by": ""})
    assert "quem está aprovando" in flash(r)[1]
    r = client.post(f"/scripts/{sid}/status", data={"status": "aprovado", "approved_by": "Editor"})
    assert flash(r) == ("Status: aprovado.", "")

    # exportações
    md = client.get(f"/scripts/{sid}/export.md").text
    assert "# A fuga de Jonas" in md and "[x] (texto_biblico)" in md
    srt = client.get(f"/scripts/{sid}/export.srt").text
    assert srt.startswith("1\n00:00:00,000")

    # calendário: aprovar sem roteiro é bloqueado
    r = client.post("/calendar/new", data={"pauta_id": pid, "platform": "tiktok", "day": "2027-01-10", "hour": "18:30"})
    eid = int(loc(r).rsplit("/", 1)[1])
    r = client.post(f"/calendar/{eid}/status", data={"status": "aprovado"})
    assert "roteiro APROVADO" in flash(r)[1]
    client.post(f"/calendar/{eid}", data={"platform": "tiktok", "day": "2027-01-10", "hour": "18:30",
                                          "script_id": sid, "platform_title": "Jonas fugiu para o lado oposto"})
    assert flash(client.post(f"/calendar/{eid}/status", data={"status": "aprovado"}))[0] == "Status: aprovado."
    # publicar exige link
    assert "link" in flash(client.post(f"/calendar/{eid}/status", data={"status": "publicado"}))[1]
    r = client.post(f"/calendar/{eid}/status", data={"status": "publicado", "published_url": "https://tiktok.com/@x/video/1"})
    assert flash(r)[0] == "Status: publicado."
    db.expire_all()
    assert db.get(Pauta, pid).status == "publicada"
    assert client.get("/calendar?month=2027-01").status_code == 200
    assert client.get(f"/calendar/{eid}").status_code == 200

    # editar roteiro aprovado invalida a aprovação
    r = client.post(f"/scripts/{sid}", data={"title": "A fuga de Jonas (v2)"})
    assert "voltou para revisão" in flash(r)[0]
    db.expire_all()
    assert db.get(Script, sid).status == "revisao"


def test_same_title_on_two_platforms_warns(client, db):
    pid = make_pauta(client, db)
    for plat in ("tiktok", "reels"):
        client.post("/calendar/new", data={"pauta_id": pid, "platform": plat, "day": "2027-01-11", "platform_title": "Mesmo título"})
    e = db.scalar(select(CalendarEntry).where(CalendarEntry.pauta_id == pid))
    assert "Título idêntico" in client.get(f"/calendar/{e.id}").text


def test_calendar_rejects_script_from_other_pauta(client, db):
    p1, p2 = make_pauta(client, db), make_pauta(client, db, title="outra pauta")
    r = client.post(f"/pautas/{p2}/scripts/template", data={"preset": "15-30s"})
    sid = int(loc(r).rsplit("/", 1)[1])
    r = client.post("/calendar/new", data={"pauta_id": p1, "platform": "tiktok", "day": "2027-01-12", "script_id": sid})
    assert "não pertence" in flash(r)[1]


def test_manual_json_import_sends_claims_to_fact_check(client, db):
    pid = make_pauta(client, db)
    payload = {"title": "Jonas e Társis", "alt_titles": ["A", "B"], "hooks": ["H1"],
               "scenes": [{"beat": "Hook inicial", "narration": "Jonas recebeu uma missão.", "image_prompt": "ancient port"}],
               "hashtags": ["jonas", "biblia"], "claims": [{"text": "Társis ficava a oeste.", "kind": "hipotese"}]}
    r = client.post(f"/pautas/{pid}/scripts/import", data={"preset": "15-30s", "payload": json.dumps(payload)})
    assert loc(r).startswith("/scripts/")
    c = db.scalar(select(Claim).where(Claim.pauta_id == pid))
    assert c.kind == "hipotese" and not c.verified
    r = client.post(f"/pautas/{pid}/scripts/import", data={"preset": "15-30s", "payload": "{not json"})
    assert "JSON inválido" in flash(r)[1]
    r = client.post(f"/pautas/{pid}/hooks/import", data={"payload": '{"hooks":[{"text":"Gancho importado aqui","structure":"pergunta"}]}'})
    assert "1 ganchos importados" in flash(r)[0]


def test_ai_route_without_provider_fails_gracefully(client, db):
    pid = make_pauta(client, db)
    r = client.post(f"/pautas/{pid}/hooks/ai")
    assert "desativada" in flash(r)[1]
    assert "Copiar prompt" in client.get(f"/pautas/{pid}/hooks").text


def test_opportunity_without_evidence_cannot_be_trend(client, db):
    ch = bible(db)
    data = {"channel_id": ch.id, "subject": "Tema sem prova", "urgency": "alta", "competition": "baixa",
            "growth_potential": "alta", "format": "short_narrado", "s_interest": "25", "s_retention": "25",
            "s_share": "20", "s_originality": "15", "s_search": "10", "s_ease": "5"}
    r = client.post("/opportunities/new", data=data)
    oid = int(loc(r).rsplit("/", 1)[1])
    opp = db.get(Opportunity, oid)
    assert opp.s_interest == 0 and opp.score_total == 75 and opp.category == "EXPERIMENTAL"
    client.post(f"/opportunities/{oid}/evidence", data={"url": "https://news.example.com/x", "note": "matéria"})
    client.post(f"/opportunities/{oid}", data=data)
    db.expire_all()
    opp = db.get(Opportunity, oid)
    assert opp.score_total == 100 and opp.category == "EXPLOSIVO"
    r = client.post(f"/opportunities/{oid}/to-pauta")
    p = db.get(Pauta, int(loc(r).rsplit("/", 1)[1]))
    assert p.opportunity_id == oid and p.priority == 1


def test_radar_collect_and_promote(client, db):
    r = client.post("/radar/collect", data={"sources": ["google_trends", "wikipedia"]})
    assert "segundo plano" in flash(r)[0]  # TestClient executa a tarefa ao fim da resposta
    sig = db.scalar(select(TrendSignal).where(TrendSignal.title == "corinthians x palmeiras"))
    r = client.post(f"/radar/signals/{sig.id}/promote", data={"channel_id": sig.channel_id})
    oid = int(loc(r).rsplit("/", 1)[1])
    opp = db.get(Opportunity, oid)
    assert len(opp.evidence) == 2 and opp.urgency == "alta"
    page = client.get(f"/opportunities/{oid}").text
    assert "Sugestão pelas evidências" in page and "21" in page
    assert client.get("/radar?status=promovido").status_code == 200


def test_csv_import_and_export(client, db):
    csv_text = ("canal_slug,titulo,angulo,formato,serie,prioridade,fatos\n"
                "corinthians,O título de 1977,Fim do jejum,short_narrado,Grandes conquistas,1,Fato 1 | Fato 2\n"
                "corinthians,O título de 1977,dup,short_narrado,,3,\n"
                "inexistente,X,,short_narrado,,3,\n")
    r = client.post("/pautas/import", files={"file": ("p.csv", csv_text.encode(), "text/csv")})
    ok, err = flash(r)
    assert "1 criadas, 1 duplicadas" in ok and "inexistente" in err
    p = db.scalar(select(Pauta).where(Pauta.title == "O título de 1977"))
    assert p.fact_lines == ["Fato 1", "Fato 2"]
    assert "O título de 1977" in client.get("/pautas/export.csv").text


def test_channels_crud_adds_new_niche(client, db):
    data = {"slug": "historia-militar", "name": "História Militar", "keywords": "batalha\nguerra",
            "news_queries": "batalha histórica", "wiki_articles": "pt:Segunda_Guerra_Mundial", "color": "#aa3333", "active": "on"}
    r = client.post("/channels/new", data=data)
    assert flash(r)[0] == "Canal criado."
    ch = db.scalar(select(Channel).where(Channel.slug == "historia-militar"))
    assert ch.keywords == ["batalha", "guerra"] and ch.active
    assert "Já existe" in flash(client.post("/channels/new", data=data))[1]
    assert flash(client.post("/channels/new", data={**data, "slug": "Com Espaço"}))[1]


def test_concurrent_collection_is_blocked(client, db):
    from app.models import RunLog
    db.add(RunLog(kind="radar_collect"))
    db.commit()
    r = client.post("/radar/collect", data={"sources": ["google_trends"]})
    assert "em andamento" in flash(r)[1]
