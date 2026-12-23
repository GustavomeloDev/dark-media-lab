"""Fatos-chave ligados às afirmações: exclusão conjunta e rótulo de tipo e situação."""
import pytest
from sqlalchemy import select, text

from app.domain.facts import labeled_facts, remove_fact
from app.models import Claim, Pauta, Script
from app.services.generation import hooks_prompt, script_prompt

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


# ---------------------------------------------------------------- rótulos (prompts e página)
RULE = "Não apresente tradição, hipótese ou item não verificado (ou sem checagem registrada) como fato comprovado."


@pytest.fixture
def labeled(client, db):
    pid = make_pauta(client, db, key_facts="É uma hipótese\n- Consta no texto\nSem registro\nRepetida")
    add(db, pid, ("é UMA hipótese", "hipotese", False), ("Consta no texto", "texto_biblico", True),
        ("Repetida", "fato", True), ("repetida", "tradicao", False))
    return db.get(Pauta, pid)


EXPECTED = [("Hipótese histórica / interpretação; não verificada", "É uma hipótese"),
            ("Texto bíblico; verificada", "Consta no texto"), ("sem checagem registrada", "Sem registro"),
            ("Fato verificável + Tradição religiosa; não verificada", "Repetida")]


def prompts(p) -> dict:
    return {"ganchos": hooks_prompt(p), "roteiro": script_prompt(p, "15-30s", 2.5)}


def test_labels_combine_kind_and_check_status(labeled):
    assert labeled_facts(labeled) == EXPECTED
    assert [f for _, f in EXPECTED] == labeled.fact_lines


def test_hook_and_script_prompts_show_the_labels_and_the_rule(client, db, labeled):
    before = labeled.key_facts
    block = "FATOS-CHAVE DA PAUTA:\n" + "\n".join(f"- [{label}] {fact}" for label, fact in EXPECTED)
    assert "- [Hipótese histórica / interpretação; não verificada] É uma hipótese" in block
    for name, prompt in prompts(labeled).items():
        assert block in prompt and RULE in prompt, name
    # nas telas, o prompt mostrado é o mesmo, e nada disso é gravado
    for page in ("hooks", "scripts/new"):
        assert "[Hipótese histórica / interpretação; não verificada]" in client.get(f"/pautas/{labeled.id}/{page}").text
    assert facts_of(db, labeled.id) == before and "[" not in before


def test_manual_pauta_without_claims(client, db):
    p = db.get(Pauta, make_pauta(client, db))
    assert [label for label, _ in labeled_facts(p)] == ["sem checagem registrada"] * 2
    for prompt in prompts(p).values():
        assert prompt.count("- [sem checagem registrada] ") == 2 and RULE in prompt
    assert client.get(f"/pautas/{p.id}").text.count(">sem checagem registrada</span>") == 2
    empty = db.get(Pauta, make_pauta(client, db, title="Pauta sem fatos", key_facts=""))
    assert "- (nenhum fato informado)" in hooks_prompt(empty)
    assert "Sem fatos-chave" in client.get(f"/pautas/{empty.id}").text


def test_labels_do_not_enter_the_template_script(client, db, labeled):
    client.post(f"/pautas/{labeled.id}/scripts/template", data={"preset": "15-30s"})
    narration = " ".join(sc.narration for sc in db.scalar(select(Script)).scenes)
    assert "É uma hipótese" in narration and "não verificada" not in narration


def test_page_shows_the_labels_and_escapes_html(client, db):
    evil = "<script>alert('é')</script>"
    pid = make_pauta(client, db, key_facts=f"{evil}\nOutro <b>fato</b>\nConfirmado")
    ids = add(db, pid, (evil, "tradicao", False), ("Confirmado", "fato", True))
    page = client.get(f"/pautas/{pid}").text
    assert evil not in page and "Outro <b>fato</b>" not in page and "Outro &lt;b&gt;fato&lt;/b&gt;" in page
    assert '&lt;/script&gt; <span class="badge b-warn" style="white-space:normal">Tradição religiosa; não verificada</span>' in page
    assert 'Confirmado <span class="badge b-ok" style="white-space:normal">Fato verificável; verificada</span>' in page
    client.post(f"/claims/{ids[0]}/delete")
    assert "alert(" not in client.get(f"/pautas/{pid}").text
