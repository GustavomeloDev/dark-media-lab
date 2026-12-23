"""Fatos-chave ligados às afirmações: exclusão conjunta e rótulo de tipo e situação."""
import pytest
from sqlalchemy import select, text

from app.domain.facts import remove_fact
from app.models import Claim, Pauta, Script

from .test_web_flow import flash, make_pauta

REMOVED = "O fato-chave correspondente também foi removido."
KEPT = "O fato-chave foi mantido, porque outra afirmação tem o mesmo texto."
ABSENT = "Nenhum fato-chave tinha esse texto."
SCRIPTS = "Os roteiros desta pauta não foram alterados e ainda podem conter a afirmação"


def add(db, pid, *claims, **extra) -> list[int]:
    rows = [Claim(pauta_id=pid, text=t, kind=k, verified=v) for t, k, v in claims]
    db.add_all(rows)
    db.commit()
    return [c.id for c in rows]


def facts_of(db, pid) -> str:
    db.expire_all()
    return db.get(Pauta, pid).key_facts


# ---------------------------------------------------------------- remoção da linha
@pytest.mark.parametrize("before,removed,remaining,after,result", [
    ("A um\nB dois\nC três", "B dois", [], "A um\nC três", "removido"),
    ("A um\nB dois", "b DOIS ", [], "A um", "removido"),
    ("A um\r\nB dois\r\nC três", "C três", ["A um"], "A um\r\nB dois", "removido"),
    ("  É O FIM  \n- outro • \n\n", "é o fim", [], "- outro • \n\n", "removido"),  # as outras linhas ficam como estão
    ("- É assim\nB", "é ASSIM", [], "B", "removido"),
    ("Igual\nB\nigual", "Igual", [], "B", "removido"),
    ("Só esse", "Só esse", [], "", "removido"),
    ("É o fim\nB", "É o fim", ["é O FIM"], "É o fim\nB", "mantido"),
    ("É o fim, talvez\nB", "É o fim", [], "É o fim, talvez\nB", "ausente"),  # parte do texto não conta
    ("-5 graus\n5 graus", "5 graus", ["-5 graus"], "-5 graus", "removido"),
    ("", "x", [], "", "ausente"), ("A\n-\n", "-", [], "A\n", "removido"), ("A\n \n", "  ", [], "A\n \n", "ausente"),
])
def test_remove_fact(before, removed, remaining, after, result):
    assert remove_fact(before, removed, remaining) == (after, result)


# ---------------------------------------------------------------- rota
def test_deleting_a_claim_removes_its_fact(client, db):
    pid = make_pauta(client, db, key_facts="Fica igual\nÉ UM FATO\n- fica também")
    [cid] = add(db, pid, ("é um fato", "fato", True))
    r = client.post(f"/claims/{cid}/delete")
    assert flash(r)[0] == f"Afirmação removida. {REMOVED}" and r.headers["location"].endswith("#checagem")
    assert facts_of(db, pid) == "Fica igual\n- fica também"
    assert db.scalar(select(Claim)) is None


def test_fact_stays_while_another_claim_has_the_same_text(client, db):
    pid = make_pauta(client, db, key_facts="É um fato")
    first, second = add(db, pid, ("É um fato", "fato", False), ("é UM fato", "hipotese", False))
    assert flash(client.post(f"/claims/{first}/delete"))[0] == f"Afirmação removida. {KEPT}"
    assert facts_of(db, pid) == "É um fato"
    assert flash(client.post(f"/claims/{second}/delete"))[0] == f"Afirmação removida. {REMOVED}"
    assert facts_of(db, pid) == ""


def test_same_text_in_another_pauta_does_not_keep_the_fact(client, db):
    pid, other = make_pauta(client, db, key_facts="Fato"), make_pauta(client, db, key_facts="Fato", title="Outra pauta")
    [cid] = add(db, pid, ("Fato", "fato", False))
    add(db, other, ("Fato", "fato", False))
    client.post(f"/claims/{cid}/delete")
    assert facts_of(db, pid) == "" and facts_of(db, other) == "Fato"


def test_claim_without_a_matching_fact_changes_nothing(client, db):
    pid = make_pauta(client, db)
    before = facts_of(db, pid)
    [cid] = add(db, pid, ("Uma opinião", "opiniao", False))
    assert flash(client.post(f"/claims/{cid}/delete"))[0] == f"Afirmação removida. {ABSENT}"
    assert facts_of(db, pid) == before


def test_message_warns_that_scripts_were_not_changed(client, db):
    pid = make_pauta(client, db, key_facts="Fato")
    [cid] = add(db, pid, ("Fato", "fato", False))
    db.add(Script(pauta_id=pid, duration_preset="15-30s", title="Roteiro com o Fato"))
    db.commit()
    msg = flash(client.post(f"/claims/{cid}/delete"))[0]
    assert REMOVED in msg and SCRIPTS in msg
    assert db.scalar(select(Script)).title == "Roteiro com o Fato"


def test_failure_keeps_both_the_claim_and_the_fact(app, client, db, monkeypatch):
    pid = make_pauta(client, db, key_facts="Fato")
    [cid] = add(db, pid, ("Fato", "fato", False))

    def fail(*a):
        raise RuntimeError("falha provocada")
    monkeypatch.setattr("app.web.routes.pautas.facts.remove_fact", fail)
    with pytest.raises(RuntimeError):
        client.post(f"/claims/{cid}/delete")
    with app.state.db.engine.connect() as c:
        assert c.execute(text("SELECT key_facts FROM pautas")).scalar() == "Fato"
        assert c.execute(text("SELECT count(*) FROM claims")).scalar() == 1
