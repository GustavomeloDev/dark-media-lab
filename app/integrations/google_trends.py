"""Google Trends — buscas em alta (feed RSS público por país).

Endpoint: https://trends.google.com/trending/rss?geo=BR (sem credencial).
Não é uma API oficial documentada: pode mudar sem aviso. Tratar falhas como normais.
"""
import httpx

from app.integrations.base import CollectResult, IntegrationError, SignalData, polite_get
from app.integrations.rss import parse_date, parse_xml

NS = {"ht": "https://trends.google.com/trending/rss"}
SOURCE = "google_trends"


def parse(xml_text: str) -> list[SignalData]:
    root = parse_xml(xml_text)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        news = []
        for n in item.findall("ht:news_item", NS):
            news.append({
                "title": (n.findtext("ht:news_item_title", default="", namespaces=NS) or "").strip(),
                "url": (n.findtext("ht:news_item_url", default="", namespaces=NS) or "").strip(),
                "source": (n.findtext("ht:news_item_source", default="", namespaces=NS) or "").strip(),
            })
        url = news[0]["url"] if news and news[0]["url"] else (
            f"https://trends.google.com/trends/explore?q={httpx.QueryParams({'q': title})['q']}")
        out.append(SignalData(
            source=SOURCE,
            title=title,
            url=url,
            summary=" | ".join(n["title"] for n in news[:3] if n["title"]),
            metrics={"approx_traffic": (item.findtext("ht:approx_traffic", default="", namespaces=NS) or "").strip(),
                     "news": news[:5]},
            published_at=parse_date(item.findtext("pubDate")),
        ))
    return out


def collect(client: httpx.Client, geo: str, delay: float = 0.0) -> CollectResult:
    res = CollectResult(SOURCE)
    try:
        r = polite_get(client, "https://trends.google.com/trending/rss", {"geo": geo}, delay=delay)
        res.signals = parse(r.text)
    except (httpx.HTTPError, IntegrationError) as e:
        res.errors.append(f"Google Trends: {e}")
    return res
