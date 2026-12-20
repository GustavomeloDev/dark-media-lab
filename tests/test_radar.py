from sqlalchemy import select

from app.models import Channel, TrendSignal
from app.services.radar import classify, match_keywords, run_collection


def test_match_keywords_accent_insensitive_and_word_boundary():
    assert match_keywords("Timão vence o Dérbi", ["timao", "dérbi"]) == ["timao", "dérbi"]
    assert match_keywords("Fiesta em Natalia", ["natal"]) == []


def test_classify_requires_title_hit_or_two_summary_hits(db):
    channels = list(db.scalars(select(Channel)))
    ch, hits = classify("ciclone no sul", "Alerta em Jerusalém", channels)  # 1 acerto só no resumo
    assert ch is None
    ch, _ = classify("corinthians x palmeiras", "", channels)
    assert ch.slug == "corinthians"


def test_run_collection_stores_and_dedupes(db, settings, mock_http):
    r1 = run_collection(db, settings, client=mock_http, delay=0)
    assert r1["new"] > 0 and r1["errors"] == []
    assert r1["per_source"]["google_trends"] == 2
    derby = db.scalar(select(TrendSignal).where(TrendSignal.title == "corinthians x palmeiras"))
    assert derby.channel.slug == "corinthians"
    ciclone = db.scalar(select(TrendSignal).where(TrendSignal.title == "ciclone no sul"))
    assert ciclone.channel_id is None
    r2 = run_collection(db, settings, client=mock_http, delay=0)
    assert r2["new"] == 0 and r2["duplicates"] >= r1["new"]
