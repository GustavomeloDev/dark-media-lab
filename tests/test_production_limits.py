"""Limites do texto na tela e do prompt de imagem: só avisam, nunca recusam nem cortam."""
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.domain.production import production_warnings
from app.models import Pauta, Script
from app.services import package as pk
from app.services.generation import SCENE_INSTRUCTIONS, script_prompt

from .test_package import EXAMPLE, dumps
from .test_web_flow import make_pauta

LONG_PROMPT = "Vertical 9:16 photograph of a river, " + "very detailed " * 25 + "no people, no text"


def scene(**extra):
    return SimpleNamespace(**{"beat": "B", "narration": "n", "on_screen_text": "Título\nDetalhe",
                              "image_prompt": "a calm sea at dawn", **extra})


@pytest.mark.parametrize("extra,expected", [
    ({"on_screen_text": "a" * 31}, "título na tela com 31 caracteres (limite 30)"),
    ({"on_screen_text": "a\n" + "b" * 61}, "detalhe na tela com 61 caracteres (limite 60)"),
    ({"on_screen_text": "a\nb\nc"}, "texto na tela com 3 linhas"),
    ({"on_screen_text": "Manda 👇"}, "emoji"), ({"on_screen_text": "Fé ❤️"}, "emoji"),
    ({"image_prompt": "sea " * 46}, "o prompt de imagem tem 46 palavras (limite 45)"),
    ({"image_prompt": "a sea, no people"}, "usa “no …”"), ({"image_prompt": "Vertical 9:16 sea"}, "cita “9:16”"),
    ({"image_prompt": "split composition of two glasses"}, "tela dividida ou comparação"),
    ({"image_prompt": "two glasses side by side"}, "tela dividida ou comparação"),
    ({"image_prompt": "a wall with text"}, "texto dentro da imagem"),
    ({"image_prompt": "sea, teal and gold color grade"}, "cor como estilo"),
    ({"image_prompt": "peixe no mar, água escura"}, "não estar em inglês"),
    ({"image_prompt": "  "}, "sem prompt de imagem"), ({"narration": "a\x07b"}, "caracteres de controle"),
])
def test_each_limit_only_warns(extra, expected):
    [warning] = production_warnings([scene(**extra)])
    assert warning.startswith("Cena 1 (B): ") and expected in warning


@pytest.mark.parametrize("extra", [
    {}, {"on_screen_text": "a" * 30 + "\r\n" + "b" * 60}, {"on_screen_text": ""}, {"image_prompt": "sea " * 45},
    {"on_screen_text": "Rio ~118 mg/L × Mar → 34 °C\n“médias” • ½ — ok"},
    {"image_prompt": "a golden sunset over the snow, gold coins on a wooden table"},
    {"image_prompt": "north wind over a volcano, notebook on a table"}])
def test_no_false_warning(extra):
    assert production_warnings([scene(**extra)]) == []


def test_package_preview_warns_and_still_saves(client, db):
    data = json.loads(json.dumps(EXAMPLE))
    data["script"]["scenes"][0].update(on_screen_text="a" * 40 + " 👇", image_prompt=LONG_PROMPT)
    warnings = pk.package_warnings(pk.parse_package(dumps(data)), 2.5)
    assert len([w for w in warnings if w.startswith("Cena 1 (Hook inicial): título na tela com 42")]) == 1
    form = {"canal": data["channel"], "duracao": "15-30s", "payload": dumps(data)}
    assert "título na tela com 42 caracteres" in client.post("/pautas/pacote", data={**form, "acao": "previa"}).text
    assert client.post("/pautas/pacote", data={**form, "acao": "gravar"}).status_code == 303
    saved = db.scalar(select(Script)).scenes[0]
    assert saved.on_screen_text == "a" * 40 + " 👇" and saved.image_prompt == LONG_PROMPT


def test_both_prompts_carry_the_limits(client, db):
    p = db.get(Pauta, make_pauta(client, db))
    for prompt in (script_prompt(p, "15-30s", 2.5), pk.package_prompt(p.channel, "15-30s", 2.5)):
        assert SCENE_INSTRUCTIONS.strip() in prompt
    for rule in ("título de até 30 caracteres", "até 60 caracteres", "Sem emoji", "até 45 palavras",
                 "separadas por \\n no JSON"):
        assert rule in SCENE_INSTRUCTIONS
    assert '"on_screen_text": "título\\ndetalhe"' in pk.package_prompt(p.channel, "15-30s", 2.5)
