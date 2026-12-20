"""Trend Radar: coleta sinais reais, associa a canais e registra a execução."""
import logging
import re
import unicodedata
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations import google_news, google_trends, wikipedia
from app.integrations.base import CollectResult
from app.models import Channel, RunLog, TrendSignal, utcnow

log = logging.getLogger(__name__)


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def match_keywords(text: str, keywords: list[str]) -> list[str]:
    t = norm(text)
    found, seen = [], set()
    for kw in keywords:
        k = norm(kw.strip())
        if k and k not in seen and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", t):
            seen.add(k)
            found.append(kw.strip())
    return found


def classify(title: str, summary: str, channels: list[Channel]) -> tuple[Channel | None, list[str]]:
    """Associa um sinal genérico a um canal.

    Precisão > cobertura: exige palavra-chave no TÍTULO (peso 2) ou duas no resumo
    (peso 1 cada). Sinais sem canal continuam visíveis em "Sem canal".
    """
    best, best_hits, best_score = None, [], 0
    for ch in channels:
        t_hits = match_keywords(title, ch.keywords or [])
        s_hits = [h for h in match_keywords(summary, ch.keywords or []) if h not in t_hits]
        score = 2 * len(t_hits) + len(s_hits)
        if score >= 2 and score > best_score:
            best, best_hits, best_score = ch, t_hits + s_hits, score
    return best, best_hits


def make_client(settings) -> httpx.Client:
    return httpx.Client(timeout=settings.http_timeout, headers={"User-Agent": settings.user_agent},
                        follow_redirects=True)


RUN_STALE_AFTER = timedelta(minutes=15)


def running_collection(db: Session) -> RunLog | None:
    """Coleta em andamento (não finalizada e iniciada há menos de 15 min)."""
    return db.scalar(select(RunLog).where(RunLog.kind == "radar_collect", RunLog.finished_at.is_(None),
                                          RunLog.started_at >= utcnow() - RUN_STALE_AFTER).limit(1))


def run_collection_background(session_factory, settings, client=None, sources=None) -> None:
    """Executa a coleta fora da requisição HTTP (sessão própria; erros vão para o log)."""
    with session_factory() as db:
        try:
            run_collection(db, settings, client=client, sources=sources)
        except Exception:  # noqa: BLE001 - registrado e marcado como falha
            log.exception("falha inesperada na coleta do radar")
            run = db.scalar(select(RunLog).where(RunLog.kind == "radar_collect", RunLog.finished_at.is_(None))
                            .order_by(RunLog.id.desc()).limit(1))
            if run:
                run.finished_at, run.ok, run.detail = utcnow(), False, "erro inesperado — ver logs/app.log"
                db.commit()


def run_collection(db: Session, settings, client: httpx.Client | None = None, sources: set[str] | None = None,
                   delay: float | None = None) -> dict:
    delay = settings.request_delay if delay is None else delay
    sources = sources or {"google_trends", "google_news", "wikipedia"}
    channels = list(db.scalars(select(Channel).where(Channel.active.is_(True))))
    by_slug = {c.slug: c for c in channels}
    run = RunLog(kind="radar_collect")
    db.add(run)
    db.commit()
    own_client = client is None
    client = client or make_client(settings)
    results: list[CollectResult] = []
    try:
        if "google_trends" in sources:
            results.append(google_trends.collect(client, settings.trends_geo, delay=0))
        if "google_news" in sources:
            qs = [(c.slug, q) for c in channels for q in (c.news_queries or [])]
            results.append(google_news.collect(client, qs, settings.news_lang, settings.trends_geo, delay=delay))
        if "wikipedia" in sources:
            arts = [(c.slug, a) for c in channels for a in (c.wiki_articles or [])]
            results.append(wikipedia.collect(client, arts, delay=delay))
    finally:
        if own_client:
            client.close()

    new, dup, errors = 0, 0, []
    existing = set(db.scalars(select(TrendSignal.dedup_key)))
    for res in results:
        errors.extend(res.errors)
        for s in res.signals:
            key = s.dedup_key()
            if key in existing:
                dup += 1
                continue
            existing.add(key)
            if s.channel_slug and s.channel_slug in by_slug:
                ch = by_slug[s.channel_slug]
                hits = match_keywords(f"{s.title} {s.summary}", ch.keywords or [])
            else:
                ch, hits = classify(s.title, s.summary, channels)
            db.add(TrendSignal(source=s.source, dedup_key=key, title=s.title[:500], url=s.url[:1000],
                               summary=s.summary, metrics=s.metrics, published_at=s.published_at,
                               channel_id=ch.id if ch else None, matched_keywords=hits))
            new += 1
    summary = {"new": new, "duplicates": dup, "errors": errors,
               "per_source": {r.source: len(r.signals) for r in results}}
    run.finished_at = utcnow()
    run.ok = not errors or new > 0
    run.detail = f"novos={new} duplicados={dup} por_fonte={summary['per_source']} erros={errors[:10]}"
    db.commit()
    log.info("radar: %s", run.detail)
    return summary
