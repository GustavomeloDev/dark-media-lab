"""Atalhos para a tela de ganchos de cada pauta."""
from app.models import Pauta, Script
from app.web.routes import hooks as hooks_routes

from .test_web_flow import bible, make_pauta


def test_every_place_links_to_the_hooks_of_the_pauta(client, db):
    pid = make_pauta(client, db)
    client.post(f"/pautas/{pid}/hooks/manual", data={"text": "Um gancho qualquer de teste", "structure": "manual"})
    s = Script(pauta_id=pid, duration_preset="15-30s", title="Roteiro")
    db.add(s)
    db.commit()
    link = f'href="/pautas/{pid}/hooks">'
    for page in ("/pautas", f"/pautas/{pid}", "/hooks"):
        assert f"{link}Ganchos (1)</a>" in client.get(page).text, page
    assert f"{link}Ganchos da pauta (1)</a>" in client.get(f"/scripts/{s.id}").text


def test_ranking_lists_recent_pautas_of_the_chosen_channel(client, db, monkeypatch):
    monkeypatch.setattr(hooks_routes, "PAUTAS_IN_RANKING", 2)
    ch = bible(db)
    assert "Nenhuma pauta ainda" in client.get("/hooks").text
    db.add_all([Pauta(channel_id=ch.id, title=f"Pauta {i}") for i in range(3)])
    db.add(Pauta(channel_id=ch.id, title="Guardada", status="arquivada"))
    db.commit()
    html = client.get(f"/hooks?channel={ch.id}").text
    assert html.count("Ganchos (0)</a>") == 2 and "2 mais recentes" in html and "Guardada" not in html
    assert "Ganchos (0)</a>" not in client.get(f"/hooks?channel={ch.id + 1}").text
