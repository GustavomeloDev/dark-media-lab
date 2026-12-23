"""Serviços de conteúdo: montagem sem commit, identidade da pauta e texto dos prompts."""
import pytest
from sqlalchemy import func, select

from app.models import Claim, Hook, Opportunity, Pauta, Scene, Script
from app.services.content import add_hooks, create_script_from_payload, pauta_key, stage_hooks, stage_script
from app.services.generation import ScriptPayload, hooks_prompt, script_prompt

from .test_web_flow import bible, flash, make_pauta

PAYLOAD = ScriptPayload(title="Título", scenes=[{"beat": "Hook inicial", "narration": "Fala."}],
                        claims=[{"text": "Uma afirmação"}])


def counts(app) -> dict:
    with app.state.db.SessionLocal() as s:  # outra conexão: só enxerga o que teve commit
        return {m.__name__: s.scalar(select(func.count(m.id))) for m in (Hook, Script, Scene, Claim)}


def test_stage_functions_do_not_commit_and_the_public_ones_do(app, client, db):
    p = db.get(Pauta, make_pauta(client, db))
    empty = counts(app)
    stage_hooks(db, p, [("Um gancho de teste", "manual")], "ia")
    stage_script(db, p, "15-30s", PAYLOAD, "importado", 2.5)
    db.flush()
    db.rollback()
    assert counts(app) == empty == {"Hook": 0, "Script": 0, "Scene": 0, "Claim": 0}
    db.expire_all()
    p = db.get(Pauta, p.id)
    add_hooks(db, p, [("Um gancho de teste", "manual"), ("um GANCHO de teste", "manual")], "ia")
    create_script_from_payload(db, p, "15-30s", PAYLOAD, "importado", 2.5)
    assert counts(app) == {"Hook": 1, "Script": 1, "Scene": 1, "Claim": 1}


def test_pauta_key_handles_accented_letters_unlike_sqlite(client, db):
    assert pauta_key(1, "  É ASSIM ") == pauta_key(1, "é assim") != pauta_key(2, "é assim")
    assert db.scalar(select(func.lower("É"))) == "É", "motivo de comparar no Python"
    csv = "canal_slug,titulo\nbiblia-fe-misterios,É o Fim\nbiblia-fe-misterios,é o fim\n"
    r = client.post("/pautas/import", files={"file": ("p.csv", csv.encode("utf-8"), "text/csv")})
    assert flash(r)[0] == "Importação: 1 criadas, 1 duplicadas ignoradas."


def test_prompts_do_not_claim_that_facts_were_verified(client, db):
    p = db.get(Pauta, make_pauta(client, db))
    for text in (hooks_prompt(p), script_prompt(p, "15-30s", 2.5)):
        assert "FATOS-CHAVE DA PAUTA:\n- [sem checagem registrada] Jonas" in text and "VERIFICADOS PELO EDITOR" not in text


@pytest.mark.parametrize("category,priority", [("EXPLOSIVO", 1), ("ALTO_POTENCIAL", 2), ("EVERGREEN", 3)])
def test_to_pauta_keeps_priority_notes_and_hooks(client, db, category, priority):
    o = Opportunity(channel_id=bible(db).id, subject="Assunto", category=category, score_total=70, hooks=["Gancho A"])
    db.add(o)
    db.commit()
    assert client.post(f"/opportunities/{o.id}/to-pauta").status_code == 303
    p = db.scalar(select(Pauta))
    assert (p.opportunity_id, p.priority, p.status) == (o.id, priority, "pesquisa")
    assert p.notes == f"Origem: oportunidade #{o.id} ({category}, score 70)."
    assert [(h.text, h.origin) for h in p.hooks] == [("Gancho A", "radar")]
