"""Pedido de produção: quem pode baixar, o que vai no arquivo, integridade e avisos."""
import hashlib
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.domain.production import production_warnings
from app.models import Claim, Pauta, Scene, Script, Source
from app.services import production

from .test_package import EXAMPLE, dumps
from .test_web_flow import flash, loc, make_pauta

DOCS = Path(__file__).parents[1] / "docs"
LONG_PROMPT = ("Vertical 9:16 aerial photograph of a clear winding river, " + "very detailed " * 25
               + "teal and warm gold color grading, no people, no text")


@pytest.fixture
def script(client, db) -> Script:
    """Roteiro aprovável: fonte, afirmação verificada e duas cenas."""
    pid = make_pauta(client, db)
    db.add_all([Source(pauta_id=pid, title="Jonas 1", kind="escritura", note="NOTA-DA-FONTE"),
                Claim(pauta_id=pid, text="Jonas embarcou", kind="texto_biblico", verified=True)])
    s = Script(pauta_id=pid, duration_preset="15-30s", title="Não é “baleia”: é peixe!", editing_notes="NOTA-DE-EDICAO",
               pinned_comment="COMENTARIO")
    s.scenes = [Scene(position=0, beat="Hook", narration="Ação, coração & <b>fé</b> \"já\" \\ fim 🐟",
                      on_screen_text="Não era baleia\nJonas 1:17", image_prompt="huge fish in the sea",
                      retention_reason="r", video_prompt="PROMPT-DE-VIDEO"),
                Scene(position=1, beat="Fim", narration="Fim.", on_screen_text="Fim", image_prompt="calm sea",
                      retention_reason="r")]
    db.add(s)
    db.commit()
    return s


def approve(client, s):
    r = client.post(f"/scripts/{s.id}/status", data={"status": "aprovado", "approved_by": "NOME-DO-APROVADOR"})
    assert flash(r)[0], flash(r)[1]


def download(client, s):
    return client.get(f"/scripts/{s.id}/pedido.json")


def refused(client, s) -> str:
    """Sem arquivo: volta ao roteiro com a explicação."""
    r = download(client, s)
    assert r.status_code == 303 and loc(r) == f"/scripts/{s.id}"
    assert not r.content and "content-disposition" not in r.headers
    page = client.get(f"/scripts/{s.id}").text
    assert "pedido.json" not in page and "O pedido só pode ser baixado" in page
    return flash(r)[1]


# ---------------------------------------------------------------- quem pode baixar
def test_approved_script_downloads(client, script):
    approve(client, script)
    assert f'href="/scripts/{script.id}/pedido.json"' in client.get(f"/scripts/{script.id}").text
    r = download(client, script)
    assert r.status_code == 200 and r.headers["content-type"] == "application/json"
    assert r.headers["content-disposition"] == f'attachment; filename="pedido-{script.id}.json"'
    assert r.headers["cache-control"] == "no-store"
    order = json.loads(r.content.decode("utf-8"))
    assert order["cenas"][0] == {"ordem": 1, "narracao": "Ação, coração & <b>fé</b> \"já\" \\ fim 🐟",
                                 "texto_na_tela": "Não era baleia\nJonas 1:17", "prompt_imagem": "huge fish in the sea"}
    assert order["roteiro"]["id"] == script.id and order["roteiro"]["titulo"] == "Não é “baleia”: é peixe!"
    assert "Não era baleia\\nJonas" in r.text  # acentos legíveis no arquivo


@pytest.mark.parametrize("status,label", [("rascunho", "Rascunho"), ("revisao", "Em revisão")])
def test_not_approved_is_refused(client, script, status, label):
    if status == "revisao":
        client.post(f"/scripts/{script.id}/status", data={"status": status})
    assert refused(client, script) == f"Pedido não gerado. O roteiro não está aprovado (situação: {label})."


def test_claim_added_after_approval_blocks_until_verified(client, db, script):
    approve(client, script)
    client.post(f"/pautas/{script.pauta_id}/claims", data={"text": "Afirmação nova", "kind": "fato"})
    db.expire_all()
    assert db.get(Script, script.id).status == "aprovado"  # a situação não muda: por isso o bloqueio extra
    assert "1 afirmação(ões) ainda não verificada(s)" in refused(client, script)
    db.scalar(select(Claim).where(Claim.text == "Afirmação nova")).verified = True
    db.commit()
    assert download(client, script).status_code == 200


def test_editing_after_approval_requires_a_new_one(client, script):
    approve(client, script)
    client.post(f"/scripts/{script.id}", data={"title": "Outro"})
    assert "Em revisão" in refused(client, script)


def test_login_is_required(client, anon, script):
    approve(client, script)
    r = download(anon, script)
    assert r.status_code == 303 and loc(r) == "/login" and "Hook" not in r.text and "content-disposition" not in r.headers


def test_unknown_script_is_404(client):
    assert client.get("/scripts/999/pedido.json").status_code == 404


# ---------------------------------------------------------------- leitura
def test_download_changes_nothing_in_the_database(client, settings, script):
    approve(client, script)
    path = Path(settings.database_url.removeprefix("sqlite:///"))
    before = path.read_bytes()
    assert download(client, script).status_code == 200
    assert download(client, script).content == download(client, script).content
    assert path.read_bytes() == before


def test_checks_and_content_come_from_the_same_moment(client, settings, script, monkeypatch):
    """Entre a conferência e o JSON, nenhuma outra gravação consegue entrar; depois, consegue."""
    approve(client, script)
    path, original, attempts = settings.database_url.removeprefix("sqlite:///"), production.order_blockers, []

    def write():
        other = sqlite3.connect(path, timeout=0)
        try:
            other.execute("UPDATE scripts SET status = 'rascunho'")
            other.commit()
            attempts.append("gravou")
        except sqlite3.OperationalError as e:
            attempts.append(str(e))
        finally:
            other.close()

    def during(s):
        result = original(s)
        write()
        return result
    monkeypatch.setattr(production, "order_blockers", during)
    assert download(client, script).status_code == 200
    write()
    assert attempts == ["database is locked", "gravou"]


# ---------------------------------------------------------------- conteúdo e integridade
def test_only_the_documented_fields_leave_the_app(client, script):
    approve(client, script)
    r = download(client, script)
    order = r.json()
    assert list(order) == ["tipo", "versao", "roteiro", "cenas", "integridade"]
    assert (order["tipo"], order["versao"]) == ("dml-pedido-producao", 1)
    assert list(order["roteiro"]) == ["id", "titulo", "aprovado_em"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", order["roteiro"]["aprovado_em"])
    assert {tuple(s) for s in order["cenas"]} == {("ordem", "narracao", "texto_na_tela", "prompt_imagem")}
    for private in ("NOME-DO-APROVADOR", "NOTA-DA-FONTE", "NOTA-DE-EDICAO", "COMENTARIO", "PROMPT-DE-VIDEO", "sqlite"):
        assert private not in r.text


def documented_integrity():
    """Executa a função publicada no contrato: se a documentação divergir do código, o teste falha."""
    code = re.search(r"```python\n(.*?)```", (DOCS / "PEDIDO_PRODUCAO.md").read_text(encoding="utf-8"), re.DOTALL)[1]
    scope = {}
    exec(code, scope)
    return scope["integridade"]


def test_integrity_can_be_recomputed_from_the_file(client, script):
    approve(client, script)
    order = json.loads(download(client, script).content)
    value = order.pop("integridade")
    canonical = json.dumps(order, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert value == "sha256:" + hashlib.sha256(canonical).hexdigest()
    assert value == documented_integrity()({**order, "integridade": value})
    order["cenas"][0]["narracao"] += " "
    assert production.integrity(order) != value


def test_documented_example_is_a_valid_order():
    example = json.loads((DOCS / "exemplo_pedido.json").read_text(encoding="utf-8"))
    assert example["integridade"] == production.integrity(example) == documented_integrity()(example)
    s = SimpleNamespace(id=example["roteiro"]["id"], title=example["roteiro"]["titulo"],
                        approved_at=datetime.strptime(example["roteiro"]["aprovado_em"], "%Y-%m-%dT%H:%M:%SZ"),
                        scenes=[SimpleNamespace(beat="", narration=c["narracao"], on_screen_text=c["texto_na_tela"],
                                                image_prompt=c["prompt_imagem"]) for c in example["cenas"]])
    assert production.build_order(s) == example and production_warnings(s.scenes) == []
    # como texto: no Windows o Git pode gravar o arquivo com \r\n
    assert (DOCS / "exemplo_pedido.json").read_text(encoding="utf-8") == production.order_bytes(s).decode("utf-8")


def test_line_break_survives_import_edit_and_download(client, db):
    data = json.loads(json.dumps(EXAMPLE))
    data["script"]["scenes"][0]["on_screen_text"] = "Título É\nDetalhe ção"
    form = {"canal": data["channel"], "duracao": "15-30s", "payload": dumps(data)}
    assert "Título É\nDetalhe ção</td>" in client.post("/pautas/pacote", data={**form, "acao": "previa"}).text
    pid = int(loc(client.post("/pautas/pacote", data={**form, "acao": "gravar"})).rsplit("/", 1)[1])
    s = db.scalar(select(Script).where(Script.pauta_id == pid))
    assert s.scenes[0].on_screen_text == "Título É\nDetalhe ção"
    assert ">Título É\nDetalhe ção</textarea>" in client.get(f"/scripts/{s.id}").text
    # o navegador envia \r\n ao salvar
    client.post(f"/scripts/{s.id}", data={f"scene-{s.scenes[0].id}-on_screen_text": "Título Ê\r\nDetalhe ção"})
    for c in db.get(Pauta, pid).claims:
        c.verified = True
    db.commit()
    approve(client, s)
    assert download(client, s).json()["cenas"][0]["texto_na_tela"] == "Título Ê\nDetalhe ção"


# ---------------------------------------------------------------- roteiros antigos
def test_old_script_downloads_whole_and_shows_every_warning(client, db, script):
    old = "Sódio no mar: ~55 a 83 milhões de anos (estimativas)"
    script.scenes = [Scene(position=i, beat=f"Cena <{i}>", narration="n", retention_reason="r", on_screen_text=old,
                           image_prompt=LONG_PROMPT) for i in range(12)]
    db.commit()
    approve(client, script)
    page = client.get(f"/scripts/{script.id}").text
    assert page.count("título na tela com 52 caracteres (limite 30)") == 12  # sem “… +N”
    assert "Cena 12 (Cena &lt;11&gt;)" in page and "Cena <11>" not in page
    order = download(client, script).json()
    assert all(c["texto_na_tela"] == old and c["prompt_imagem"] == LONG_PROMPT for c in order["cenas"])
