"""Botões de cópia e preenchimento na tela do item do calendário."""
from html.parser import HTMLParser

import pytest

from app.domain.pipeline import caption_with_hashtags, publish_kit
from app.models import CalendarEntry, Script

from .test_web_flow import make_pauta


class Page(HTMLParser):
    """Elementos por id, botões de cópia e campos da tela."""
    def __init__(self, html):
        super().__init__()
        self.by_id, self.copy, self.fill, self.fields, self.options, self._open = {}, {}, [], {}, {}, None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.by_id[a["id"]] = {"tag": tag, "attrs": a, "text": a.get("value") or ""}
            self._open = a["id"] if tag == "textarea" else None
        if "data-copy" in a:
            self.copy[a["data-copy"]] = a
        if "data-fill" in a:
            self.fill.append(a)
        if a.get("data-fill-with"):
            self.fields[a["data-fill-with"]] = a
        if tag == "option" and "data-title" in a:
            self.options[a["value"]] = a

    def handle_endtag(self, tag):
        if tag == "textarea":
            self._open = None

    def handle_data(self, data):
        if self._open:
            self.by_id[self._open]["text"] += data


@pytest.mark.parametrize("text,tags,expected", [
    ("Descrição.", ["#Jonas", "#Bíblia"], "Descrição.\n\n#Jonas #Bíblia"),
    ("Já tem #jonas aqui.", ["#Jonas", "#Fé"], "Já tem #jonas aqui.\n\n#Fé"),
    ("Tem #Jonas2, que é outra.", ["#Jonas"], "Tem #Jonas2, que é outra.\n\n#Jonas"),
    ("Final com #FÉ.", ["#Fé"], "Final com #FÉ."),
    ("", ["#Jonas"], "#Jonas"), ("  Só texto \n", [], "Só texto"), ("", [], ""), (None, None, "")])
def test_caption_adds_only_missing_hashtags(text, tags, expected):
    assert caption_with_hashtags(text, tags) == expected


def test_kit_never_replaces_a_missing_platform_title(client, db):
    pid = make_pauta(client, db)
    script = Script(pauta_id=pid, duration_preset="15-30s", title="Título do roteiro", description="Base")
    e = CalendarEntry(pauta_id=pid, platform="tiktok", script=script, platform_title="  ", platform_caption=" ")
    kit = publish_kit(e)
    assert kit["title"] == "" and kit["caption"] == "Base" and kit["caption_from_script"] is True
    assert publish_kit(CalendarEntry(platform_title="T", platform_caption="C")) == {
        "title": "T", "caption": "C", "caption_from_script": False, "comment": ""}


@pytest.fixture
def entry(client, db):
    pid = make_pauta(client, db)
    s = Script(pauta_id=pid, duration_preset="15-30s", title='Título "do" roteiro', description="Descrição <b>é</b> base",
               hashtags=["#Jonas", "#Bíblia"], pinned_comment="Você já sabia? </textarea><script>x</script>")
    db.add(s)
    db.commit()
    r = client.post("/calendar/new", data={"pauta_id": pid, "script_id": s.id, "platform": "tiktok", "day": "2027-01-10"})
    eid = int(r.headers["location"].split("?")[0].rsplit("/", 1)[1])
    return {"eid": eid, "sid": s.id, "pid": pid}


def save(client, entry, **extra):
    data = {"platform": "tiktok", "day": "2027-01-10", "hour": "12:00", "script_id": entry["sid"], **extra}
    assert client.post(f"/calendar/{entry['eid']}", data=data).status_code == 303
    return client.get(f"/calendar/{entry['eid']}").text


def test_buttons_copy_only_what_is_saved(client, entry):
    html = client.get(f"/calendar/{entry['eid']}").text
    p = Page(html)
    assert "copy-title" not in p.by_id and "disabled" in p.copy["#copy-title"]
    assert "Sem título salvo para esta plataforma" in html and "sem adaptação" in html
    assert p.by_id["copy-caption"]["text"] == "Descrição <b>é</b> base\n\n#Jonas #Bíblia"
    assert p.by_id["copy-comment"]["text"] == "Você já sabia? </textarea><script>x</script>"
    assert "<script>x</script>" not in html

    html = save(client, entry, platform_title="Título certo & final", platform_caption="Legenda própria #jonas")
    p = Page(html)
    assert p.by_id["copy-title"]["text"] == "Título certo & final" and "readonly" in p.by_id["copy-title"]["attrs"]
    assert p.by_id["copy-caption"]["text"] == "Legenda própria #jonas\n\n#Bíblia" and "sem adaptação" not in html
    assert set(p.copy) == {"#copy-title", "#copy-caption", "#copy-comment"}
    assert all("disabled" not in a and a["type"] == "button" for a in p.copy.values())


def test_not_approved_warning_disappears_after_approval(client, db, entry):
    assert "ainda não foi aprovado" in save(client, entry, platform_title="Título")
    e = db.get(CalendarEntry, entry["eid"])
    e.status = "aprovado"
    db.commit()
    assert "ainda não foi aprovado" not in client.get(f"/calendar/{entry['eid']}").text


def test_entry_without_script_has_no_comment_to_copy(client, db):
    pid = make_pauta(client, db)
    r = client.post("/calendar/new", data={"pauta_id": pid, "platform": "tiktok", "day": "2027-01-10"})
    html = client.get(r.headers["location"]).text
    p = Page(html)
    assert all("disabled" in a for a in p.copy.values()) and "Vincule um roteiro" in html


def test_fill_button_has_the_data_but_does_not_submit(client, db, entry):
    p = Page(client.get(f"/calendar/{entry['eid']}").text)
    [button] = p.fill
    assert button["type"] == "button" and button["data-fill"] == "#entry-script" and "name" not in button
    assert p.fields["title"]["name"] == "platform_title" and p.fields["caption"]["name"] == "platform_caption"
    option = p.options[str(entry["sid"])]  # os dados acompanham o roteiro ESCOLHIDO na lista
    assert option["data-title"] == 'Título "do" roteiro'
    assert option["data-caption"] == "Descrição <b>é</b> base\n\n#Jonas #Bíblia"
    assert p.fields["title"]["value"] == ""  # abrir a tela não preenche nem grava
    db.expire_all()
    e = db.get(CalendarEntry, entry["eid"])
    assert (e.platform_title, e.platform_caption, e.status) == ("", "", "planejado")
