from datetime import date
from types import SimpleNamespace

import httpx
import pytest

from app.integrations import google_news, google_trends, wikipedia
from app.integrations.base import IntegrationError, polite_get
from app.integrations.llm import AnthropicProvider, LLMProvider, LLMUnavailable
from app.services.generation import HooksPayload, ScriptPayload, parse_payload

from .conftest import FIX


def test_trends_parse():
    sigs = google_trends.parse((FIX / "trends.xml").read_text(encoding="utf-8"))
    assert [s.title for s in sigs] == ["corinthians x palmeiras", "ciclone no sul"]
    assert sigs[0].metrics["approx_traffic"] == "50.000+"
    assert sigs[0].url == "https://example.com/derbi"
    assert len(sigs[0].metrics["news"]) == 2
    assert sigs[0].published_at.year == 2026


def test_news_parse():
    sigs = google_news.parse((FIX / "news.xml").read_text(encoding="utf-8"), "arqueologia", "biblia")
    assert len(sigs) == 2 and sigs[0].metrics["publisher"] == "Jornal" and sigs[0].channel_slug == "biblia"


def test_invalid_rss_raises():
    with pytest.raises(IntegrationError):
        google_trends.parse("<rss><broken>")


def test_wikipedia_growth_and_errors(mock_http):
    m = wikipedia.growth([100] * 21 + [250] * 7)
    assert m["growth_ratio"] == 2.5
    with pytest.raises(IntegrationError):
        wikipedia.growth([1, 2, 3])
    res = wikipedia.collect(mock_http, [("c", "pt:Artigo_X"), ("c", "pt:Inexistente")], today=date(2026, 12, 20), delay=0)
    assert len(res.signals) == 1 and "+150%" in res.signals[0].title
    assert len(res.errors) == 1 and "Inexistente" in res.errors[0]
    assert wikipedia.parse_article("en:Black hole") == ("en.wikipedia", "Black_hole")


def test_polite_get_retries_on_429():
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "0"}) if calls["n"] < 2 else httpx.Response(200, text="ok")

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert polite_get(c, "https://x.test/", delay=0).text == "ok"
    assert calls["n"] == 2


def test_polite_get_gives_up():
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429))) as c:
        with pytest.raises(httpx.HTTPStatusError):
            polite_get(c, "https://x.test/", delay=0, retries=1)


# ---- validação de payloads (IA / importação manual) ----
def test_parse_payload_accepts_code_fence_and_normalizes():
    raw = '```json\n{"title":"Título","scenes":[{"beat":"Hook","narration":"Olá"}],"hashtags":["fe","#Fe","biblia"]}\n```'
    p = parse_payload(ScriptPayload, raw)
    assert p.hashtags == ["#fe", "#biblia"]


def test_parse_payload_rejects_invalid():
    with pytest.raises(ValueError, match="JSON inválido"):
        parse_payload(ScriptPayload, '{"title":"x","scenes":[]}')
    p = parse_payload(HooksPayload, {"hooks": [{"text": "Um gancho bom aqui", "structure": "inexistente"}]})
    assert p.hooks[0].structure == "manual"


# ---- provedor de IA com cliente falso (sem rede, sem chave) ----
class FakeStream:
    def __init__(self, msg):
        self.msg = msg

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


def fake_client(msg, captured):
    def stream(**kwargs):
        captured.update(kwargs)
        return FakeStream(msg)
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=stream)))


def test_anthropic_provider_returns_json():
    msg = SimpleNamespace(stop_reason="end_turn", usage={}, content=[SimpleNamespace(type="text", text='{"hooks": []}')])
    captured = {}
    prov = AnthropicProvider("claude-opus-5-5", "high", client=fake_client(msg, captured))
    assert prov.generate_json("sys", "prompt", {"type": "object"}) == {"hooks": []}
    assert captured["model"] == "claude-opus-5-5"
    assert captured["output_config"]["format"]["type"] == "json_schema"
    assert captured["thinking"] == {"type": "adaptive"}


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_anthropic_provider_stop_reasons(stop):
    msg = SimpleNamespace(stop_reason=stop, usage={}, content=[])
    with pytest.raises(IntegrationError):
        AnthropicProvider("m", client=fake_client(msg, {})).generate_json("s", "p", {})


def test_null_provider_is_explicit():
    with pytest.raises(LLMUnavailable):
        LLMProvider().generate_json("s", "p", {})
