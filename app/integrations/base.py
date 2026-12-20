"""Contrato comum das integrações (desacopladas do restante do sistema)."""
import hashlib
from dataclasses import dataclass, field
from datetime import datetime


class IntegrationError(RuntimeError):
    pass


@dataclass
class SignalData:
    source: str
    title: str
    url: str
    summary: str = ""
    metrics: dict = field(default_factory=dict)
    published_at: datetime | None = None
    channel_slug: str | None = None  # quando a coleta já é específica de um canal

    def dedup_key(self) -> str:
        day = self.published_at.strftime("%Y-%m-%d") if self.published_at else ""
        raw = f"{self.source}|{self.channel_slug or ''}|{self.url or self.title}|{day}"
        return hashlib.sha256(raw.encode()).hexdigest()


@dataclass
class CollectResult:
    source: str
    signals: list[SignalData] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def polite_get(client, url: str, params: dict | None = None, delay: float = 1.0, retries: int = 2):
    """GET com intervalo entre chamadas e nova tentativa em 429/503 (respeita Retry-After).

    Fontes públicas sem credencial limitam requisições em rajada; respeitar isso é
    obrigatório (e evita bloqueio do IP).
    """
    import time


    attempt = 0
    while True:
        if delay:
            time.sleep(delay)
        r = client.get(url, params=params)
        if r.status_code in (429, 503) and attempt < retries:
            attempt += 1
            try:
                wait = min(30.0, float(r.headers.get("Retry-After", "")))
            except ValueError:
                wait = 2.0 * (2 ** attempt)
            time.sleep(wait if delay else 0)
            continue
        r.raise_for_status()
        return r
