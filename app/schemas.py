"""Validação dos formulários (entrada humana)."""
from datetime import date, datetime, time

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.domain.enums import CALENDAR_STATUS, CLAIM_KINDS, FORMATS, LEVELS, PAUTA_STATUS, PLATFORMS, SOURCE_KINDS


def lines(v: str | list | None) -> list[str]:
    if isinstance(v, list):
        return [x.strip() for x in v if x and x.strip()]
    return [l.strip() for l in (v or "").splitlines() if l.strip()]


def errors_to_text(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:6])


def _in(choices: dict, v: str, name: str) -> str:
    if v not in choices:
        raise ValueError(f"{name} inválido")
    return v


class ChannelForm(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]{2,60}$")
    name: str = Field(min_length=2, max_length=120)
    niche: str = ""
    editorial_goal: str = ""
    guidelines: str = ""
    keywords: list[str] = []
    news_queries: list[str] = []
    wiki_articles: list[str] = []
    requires_claim_classification: bool = False
    color: str = Field(default="#7c5cff", pattern=r"^#[0-9a-fA-F]{6}$")
    active: bool = True

    @field_validator("keywords", "news_queries", "wiki_articles", mode="before")
    @classmethod
    def split(cls, v):
        return lines(v)


class PautaForm(BaseModel):
    channel_id: int
    title: str = Field(min_length=3, max_length=300)
    angle: str = ""
    key_facts: str = ""
    format: str = "short_narrado"
    series: str = ""
    status: str = "ideia"
    priority: int = Field(default=3, ge=1, le=5)
    notes: str = ""

    @field_validator("format")
    @classmethod
    def v_format(cls, v):
        return _in(FORMATS, v, "formato")

    @field_validator("status")
    @classmethod
    def v_status(cls, v):
        return _in(PAUTA_STATUS, v, "status")


class SourceForm(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    url: str = Field(default="", max_length=1000)
    kind: str = "outro"
    note: str = ""

    @field_validator("kind")
    @classmethod
    def v_kind(cls, v):
        return _in(SOURCE_KINDS, v, "tipo de fonte")

    @field_validator("url")
    @classmethod
    def v_url(cls, v):
        v = v.strip()
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("URL deve começar com http:// ou https://")
        return v


class ClaimForm(BaseModel):
    text: str = Field(min_length=3)
    kind: str = "fato"
    source_id: int | None = None

    @field_validator("kind")
    @classmethod
    def v_kind(cls, v):
        return _in(CLAIM_KINDS, v, "tipo de afirmação")

    @field_validator("source_id", mode="before")
    @classmethod
    def empty_none(cls, v):
        return None if v in ("", None) else v


class OpportunityForm(BaseModel):
    channel_id: int
    subject: str = Field(min_length=3, max_length=300)
    why_interest: str = ""
    competition: str = "desconhecida"
    growth_potential: str = "desconhecida"
    urgency: str = "media"
    angle: str = ""
    suggested_title: str = ""
    hook_1: str = ""
    hook_2: str = ""
    hook_3: str = ""
    format: str = "short_narrado"
    series_potential: str = ""
    s_interest: int = 0
    s_retention: int = 0
    s_share: int = 0
    s_originality: int = 0
    s_search: int = 0
    s_ease: int = 0
    evergreen: bool = False
    saturated: bool = False

    @field_validator("competition", "growth_potential", "urgency")
    @classmethod
    def v_level(cls, v):
        return _in(LEVELS, v, "nível")

    @field_validator("format")
    @classmethod
    def v_format(cls, v):
        return _in(FORMATS, v, "formato")


class EvidenceForm(BaseModel):
    url: str = Field(min_length=8, max_length=1000)
    note: str = ""

    @field_validator("url")
    @classmethod
    def v_url(cls, v):
        if not v.strip().startswith(("http://", "https://")):
            raise ValueError("Evidência precisa ser um link verificável (http/https)")
        return v.strip()


class CalendarForm(BaseModel):
    pauta_id: int
    script_id: int | None = None
    platform: str
    day: date
    hour: time = time(12, 0)
    platform_title: str = Field(default="", max_length=300)
    platform_caption: str = ""
    notes: str = ""

    @field_validator("platform")
    @classmethod
    def v_platform(cls, v):
        return _in(PLATFORMS, v, "plataforma")

    @field_validator("script_id", mode="before")
    @classmethod
    def empty_none(cls, v):
        return None if v in ("", None) else v

    @property
    def scheduled_at(self) -> datetime:
        return datetime.combine(self.day, self.hour)


class CalendarStatusForm(BaseModel):
    status: str
    published_url: str = ""

    @field_validator("status")
    @classmethod
    def v_status(cls, v):
        return _in(CALENDAR_STATUS, v, "status")


def form_bools(data: dict, *names: str) -> dict:
    """Checkboxes ausentes no POST significam False."""
    d = dict(data)
    for n in names:
        d[n] = n in data and data[n] not in ("", "0", "false", "off")
    return d
