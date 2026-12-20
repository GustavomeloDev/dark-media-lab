"""Google Notícias — busca por RSS (sem credencial).

Os termos do feed restringem o uso a leitura pessoal/não comercial: aqui ele serve
apenas como radar interno de pauta; nunca republique o conteúdo das notícias.
"""
import httpx

from app.integrations.base import CollectResult, IntegrationError, SignalData, polite_get
from app.integrations.rss import parse_date, parse_xml

SOURCE = "google_news"


def parse(xml_text: str, query: str, channel_slug: str | None) -> list[SignalData]:
    root = parse_xml(xml_text)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        if not title or not link:
            continue
        src = item.find("source")
        out.append(SignalData(
            source=SOURCE,
            title=title,
            url=link,
            summary=f"Busca: {query}",
            metrics={"query": query, "publisher": (src.text or "").strip() if src is not None and src.text else ""},
            published_at=parse_date(item.findtext("pubDate")),
            channel_slug=channel_slug,
        ))
    return out


def collect(client: httpx.Client, queries: list[tuple[str, str]], lang: str, geo: str, limit: int = 15,
            delay: float = 1.5) -> CollectResult:
    """queries: lista de (slug_do_canal, termo)."""
    res = CollectResult(SOURCE)
    ceid = f"{geo}:{'pt-419' if lang.startswith('pt') else lang}"
    for slug, q in queries:
        try:
            r = polite_get(client, "https://news.google.com/rss/search",
                           {"q": f"{q} when:7d", "hl": lang, "gl": geo, "ceid": ceid}, delay=delay)
            res.signals.extend(parse(r.text, q, slug)[:limit])
        except (httpx.HTTPError, IntegrationError) as e:
            res.errors.append(f"Google Notícias ({q}): {e}")
    return res
