"""Modelos do banco (SQLAlchemy 2). Ver docs/ARQUITETURA.md §Banco de dados."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Channel(Base):
    """Um canal/nicho. Novos nichos = novas linhas, sem mudar código."""
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    niche: Mapped[str] = mapped_column(String(200), default="")
    editorial_goal: Mapped[str] = mapped_column(Text, default="")
    guidelines: Mapped[str] = mapped_column(Text, default="")
    keywords: Mapped[list] = mapped_column(JSON, default=list)       # casamento de tendências
    news_queries: Mapped[list] = mapped_column(JSON, default=list)   # buscas no Google Notícias
    wiki_articles: Mapped[list] = mapped_column(JSON, default=list)  # "pt:Título_do_artigo"
    requires_claim_classification: Mapped[bool] = mapped_column(Boolean, default=False)
    color: Mapped[str] = mapped_column(String(16), default="#7c5cff")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RunLog(Base):
    """Registro auditável de execuções (coletas do radar, chamadas de IA)."""
    __tablename__ = "run_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    detail: Mapped[str] = mapped_column(Text, default="")


class TrendSignal(Base):
    """Sinal bruto coletado de uma fonte real. Nunca é criado manualmente."""
    __tablename__ = "trend_signals"
    __table_args__ = (UniqueConstraint("dedup_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    dedup_key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(500))
    url: Mapped[str] = mapped_column(String(1000), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    channel_id: Mapped[int | None] = mapped_column(ForeignKey("channels.id", ondelete="SET NULL"), nullable=True)
    matched_keywords: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="novo")  # novo | promovido | descartado
    channel: Mapped[Channel | None] = relationship()


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    subject: Mapped[str] = mapped_column(String(300))
    why_interest: Mapped[str] = mapped_column(Text, default="")
    competition: Mapped[str] = mapped_column(String(20), default="desconhecida")
    growth_potential: Mapped[str] = mapped_column(String(20), default="desconhecida")
    urgency: Mapped[str] = mapped_column(String(20), default="media")
    angle: Mapped[str] = mapped_column(Text, default="")
    suggested_title: Mapped[str] = mapped_column(String(300), default="")
    hooks: Mapped[list] = mapped_column(JSON, default=list)
    format: Mapped[str] = mapped_column(String(40), default="short_narrado")
    series_potential: Mapped[str] = mapped_column(Text, default="")
    # SCORE DE OPORTUNIDADE (critério editorial interno, não previsão do algoritmo)
    s_interest: Mapped[int] = mapped_column(Integer, default=0)       # 0-25 (exige evidência)
    s_retention: Mapped[int] = mapped_column(Integer, default=0)      # 0-25
    s_share: Mapped[int] = mapped_column(Integer, default=0)          # 0-20
    s_originality: Mapped[int] = mapped_column(Integer, default=0)    # 0-15
    s_search: Mapped[int] = mapped_column(Integer, default=0)         # 0-10
    s_ease: Mapped[int] = mapped_column(Integer, default=0)           # 0-5
    score_total: Mapped[int] = mapped_column(Integer, default=0)
    evergreen: Mapped[bool] = mapped_column(Boolean, default=False)
    saturated: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str] = mapped_column(String(20), default="EXPERIMENTAL")
    status: Mapped[str] = mapped_column(String(20), default="aberta")  # aberta | virou_pauta | descartada
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    channel: Mapped[Channel] = relationship()
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="opportunity", cascade="all, delete-orphan")


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"))
    source: Mapped[str] = mapped_column(String(40))
    url: Mapped[str] = mapped_column(String(1000))
    note: Mapped[str] = mapped_column(Text, default="")
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    opportunity: Mapped[Opportunity] = relationship(back_populates="evidence")


class Pauta(Base):
    __tablename__ = "pautas"
    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    angle: Mapped[str] = mapped_column(Text, default="")
    key_facts: Mapped[str] = mapped_column(Text, default="")  # um fato por linha
    format: Mapped[str] = mapped_column(String(40), default="short_narrado")
    series: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default="ideia")
    priority: Mapped[int] = mapped_column(Integer, default=3)  # 1 (máx) – 5
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    channel: Mapped[Channel] = relationship()
    opportunity: Mapped[Opportunity | None] = relationship()
    sources: Mapped[list["Source"]] = relationship(back_populates="pauta", cascade="all, delete-orphan")
    claims: Mapped[list["Claim"]] = relationship(back_populates="pauta", cascade="all, delete-orphan")
    hooks: Mapped[list["Hook"]] = relationship(back_populates="pauta", cascade="all, delete-orphan")
    scripts: Mapped[list["Script"]] = relationship(back_populates="pauta", cascade="all, delete-orphan")

    @property
    def fact_lines(self) -> list[str]:
        return [l.strip(" -•\t") for l in self.key_facts.splitlines() if l.strip(" -•\t")]


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    pauta_id: Mapped[int] = mapped_column(ForeignKey("pautas.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(1000), default="")
    kind: Mapped[str] = mapped_column(String(20), default="outro")
    note: Mapped[str] = mapped_column(Text, default="")
    accessed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    pauta: Mapped[Pauta] = relationship(back_populates="sources")


class Claim(Base):
    """Afirmação factual do roteiro. Precisa estar verificada antes da aprovação."""
    __tablename__ = "claims"
    id: Mapped[int] = mapped_column(primary_key=True)
    pauta_id: Mapped[int] = mapped_column(ForeignKey("pautas.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="fato")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True)
    pauta: Mapped[Pauta] = relationship(back_populates="claims")
    source: Mapped[Source | None] = relationship()


class Hook(Base):
    __tablename__ = "hooks"
    id: Mapped[int] = mapped_column(primary_key=True)
    pauta_id: Mapped[int] = mapped_column(ForeignKey("pautas.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    structure: Mapped[str] = mapped_column(String(40), default="manual")
    origin: Mapped[str] = mapped_column(String(20), default="manual")  # template | ia | manual | radar
    # Avaliação humana 1-5 (None = não avaliado)
    r_clarity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    r_curiosity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    r_impact: Mapped[int | None] = mapped_column(Integer, nullable=True)
    r_originality: Mapped[int | None] = mapped_column(Integer, nullable=True)
    r_connection: Mapped[int | None] = mapped_column(Integer, nullable=True)
    r_coherence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lint_flags: Mapped[list] = mapped_column(JSON, default=list)
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    pauta: Mapped[Pauta] = relationship(back_populates="hooks")

    RATING_FIELDS = ("r_clarity", "r_curiosity", "r_impact", "r_originality", "r_connection", "r_coherence")

    @property
    def rating_total(self) -> int | None:
        vals = [getattr(self, f) for f in self.RATING_FIELDS]
        return None if any(v is None for v in vals) else sum(vals)


class Script(Base):
    __tablename__ = "scripts"
    id: Mapped[int] = mapped_column(primary_key=True)
    pauta_id: Mapped[int] = mapped_column(ForeignKey("pautas.id", ondelete="CASCADE"))
    duration_preset: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300), default="")
    alt_titles: Mapped[list] = mapped_column(JSON, default=list)
    hooks: Mapped[list] = mapped_column(JSON, default=list)  # 10 aberturas do roteiro
    status: Mapped[str] = mapped_column(String(20), default="rascunho")
    origin: Mapped[str] = mapped_column(String(20), default="template")
    cta: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    pinned_comment: Mapped[str] = mapped_column(Text, default="")
    music: Mapped[str] = mapped_column(Text, default="")
    editing_notes: Mapped[str] = mapped_column(Text, default="")
    words_per_second: Mapped[float] = mapped_column(Float, default=2.5)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approved_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    pauta: Mapped[Pauta] = relationship(back_populates="scripts")
    scenes: Mapped[list["Scene"]] = relationship(back_populates="script", cascade="all, delete-orphan",
                                                 order_by="Scene.position")


class Scene(Base):
    __tablename__ = "scenes"
    id: Mapped[int] = mapped_column(primary_key=True)
    script_id: Mapped[int] = mapped_column(ForeignKey("scripts.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    beat: Mapped[str] = mapped_column(String(60))
    narration: Mapped[str] = mapped_column(Text, default="")
    on_screen_text: Mapped[str] = mapped_column(Text, default="")
    retention_reason: Mapped[str] = mapped_column(Text, default="")  # por que continuar assistindo?
    visual_description: Mapped[str] = mapped_column(Text, default="")
    image_prompt: Mapped[str] = mapped_column(Text, default="")
    video_prompt: Mapped[str] = mapped_column(Text, default="")
    camera: Mapped[str] = mapped_column(Text, default="")
    sfx: Mapped[str] = mapped_column(Text, default="")
    transition: Mapped[str] = mapped_column(String(120), default="")
    target_seconds: Mapped[float] = mapped_column(Float, default=0)
    script: Mapped[Script] = relationship(back_populates="scenes")


class CalendarEntry(Base):
    __tablename__ = "calendar_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    pauta_id: Mapped[int] = mapped_column(ForeignKey("pautas.id", ondelete="CASCADE"))
    script_id: Mapped[int | None] = mapped_column(ForeignKey("scripts.id", ondelete="SET NULL"), nullable=True)
    platform: Mapped[str] = mapped_column(String(30))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime)  # horário local (DML_TIMEZONE)
    status: Mapped[str] = mapped_column(String(20), default="planejado")
    platform_title: Mapped[str] = mapped_column(String(300), default="")
    platform_caption: Mapped[str] = mapped_column(Text, default="")
    published_url: Mapped[str] = mapped_column(String(1000), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    pauta: Mapped[Pauta] = relationship()
    script: Mapped[Script | None] = relationship()


class User(Base):
    """Conta local (Etapa 3.2). Nesta versão: um único administrador, criado só pelo terminal
    (`python -m app.auth criar-usuario`). A senha nunca é guardada: só o hash scrypt autodescritivo."""
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True)  # normalizado em minúsculas
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    def __repr__(self) -> str:  # nunca inclui o hash
        return f"<User id={self.id} username={self.username!r} active={self.is_active}>"



class UserSession(Base):
    """Sessão de login (Etapa 3.3). Guarda só o SHA-256 do token: o token puro fica apenas
    no cookie do navegador. Datas em UTC, como no resto do banco."""
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    def __repr__(self) -> str:  # nunca inclui o hash do token
        return f"<UserSession id={self.id} user_id={self.user_id} revoked={self.revoked_at is not None}>"


class LoginAttempt(Base):
    """Tentativa de login, para o limite de tentativas (Etapa 3.3). Registra também nomes
    inexistentes (normalizados e truncados em 64 caracteres), para não revelar quais existem."""
    __tablename__ = "login_attempts"
    __table_args__ = (Index("ix_login_attempts_username_attempted_at", "username", "attempted_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64))
    attempted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    succeeded: Mapped[bool] = mapped_column(Boolean, default=False)
