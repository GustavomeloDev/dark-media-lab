"""Wikimedia Pageviews API — interesse por artigo (sem credencial, dados oficiais).

Mede crescimento: média dos últimos 7 dias vs. média dos 21 dias anteriores.
Documentação: https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/
"""
from datetime import date, datetime, timedelta
from urllib.parse import quote

import httpx

from app.integrations.base import CollectResult, IntegrationError, SignalData, polite_get

SOURCE = "wikipedia"
API = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article"


def growth(views: list[int]) -> dict:
    if len(views) < 14:
        raise IntegrationError("Série curta demais para calcular crescimento.")
    recent, base = views[-7:], views[:-7]
    r_avg = sum(recent) / len(recent)
    b_avg = sum(base) / len(base) if base else 0
    ratio = (r_avg / b_avg) if b_avg else 0.0
    return {"recent_avg": round(r_avg, 1), "baseline_avg": round(b_avg, 1), "growth_ratio": round(ratio, 3),
            "last_day": views[-1]}


def parse_article(spec: str) -> tuple[str, str]:
    """'pt:Sport_Club_Corinthians_Paulista' -> ('pt.wikipedia', 'Sport_Club_Corinthians_Paulista')."""
    if ":" not in spec:
        return "pt.wikipedia", spec.strip().replace(" ", "_")
    lang, title = spec.split(":", 1)
    return f"{lang.strip()}.wikipedia", title.strip().replace(" ", "_")


def collect(client: httpx.Client, articles: list[tuple[str, str]], today: date | None = None,
            delay: float = 1.0) -> CollectResult:
    """articles: lista de (slug_do_canal, 'pt:Artigo')."""
    res = CollectResult(SOURCE)
    end = (today or date.today()) - timedelta(days=1)
    start = end - timedelta(days=27)
    for slug, spec in articles:
        project, title = parse_article(spec)
        url = f"{API}/{project}/all-access/user/{quote(title, safe='')}/daily/{start:%Y%m%d}/{end:%Y%m%d}"
        try:
            r = polite_get(client, url, delay=delay)
            items = r.json().get("items", [])
            m = growth([int(i["views"]) for i in items])
            pct = (m["growth_ratio"] - 1) * 100
            lang = project.split(".")[0]
            res.signals.append(SignalData(
                source=SOURCE,
                title=f"{title.replace('_', ' ')} — Wikipedia {lang}: {pct:+.0f}% (7d vs 21d)",
                url=f"https://pageviews.wmcloud.org/?project={project}.org&pages={quote(title)}&range=latest-30",
                summary=f"Média 7d: {m['recent_avg']} | média 21d anteriores: {m['baseline_avg']}",
                metrics={**m, "article": spec, "period_end": end.isoformat()},
                published_at=datetime(end.year, end.month, end.day),
                channel_slug=slug,
            ))
        except (httpx.HTTPError, IntegrationError, KeyError, ValueError) as e:
            res.errors.append(f"Wikipedia ({spec}): {e}")
    return res
