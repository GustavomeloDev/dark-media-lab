from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import scoring
from app.domain.hooks import lint_hook
from app.models import Channel, Evidence, Hook, Opportunity, Pauta, RunLog, TrendSignal
from app.schemas import EvidenceForm, OpportunityForm, errors_to_text, form_bools
from app.services.radar import run_collection_background, running_collection
from app.web.deps import form_data, get_db, get_or_404, get_settings, redirect, render

router = APIRouter()


@router.get("/radar")
def radar(request: Request, channel: str = "", source: str = "", status: str = "novo", db: Session = Depends(get_db)):
    q = select(TrendSignal)
    if status:
        q = q.where(TrendSignal.status == status)
    if source:
        q = q.where(TrendSignal.source == source)
    if channel == "none":
        q = q.where(TrendSignal.channel_id.is_(None))
    elif channel:
        q = q.where(TrendSignal.channel_id == int(channel))
    signals = list(db.scalars(q.order_by(TrendSignal.fetched_at.desc(), TrendSignal.id.desc()).limit(300)))
    channels = list(db.scalars(select(Channel).order_by(Channel.id)))
    last_run = db.scalar(select(RunLog).where(RunLog.kind == "radar_collect").order_by(RunLog.id.desc()).limit(1))
    return render(request, "radar.html", signals=signals, channels=channels, last_run=last_run,
                  running=running_collection(db),
                  f={"channel": channel, "source": source, "status": status})


@router.post("/radar/collect")
async def collect(request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                  settings=Depends(get_settings)):
    if running_collection(db):
        return redirect("/radar", err="Já existe uma coleta em andamento. Aguarde e atualize a página.")
    data = await request.form()
    sources = set(data.getlist("sources")) or None
    background.add_task(run_collection_background, request.app.state.db.SessionLocal, settings,
                        getattr(request.app.state, "http_client", None), sources)
    return redirect("/radar", ok="Coleta iniciada em segundo plano (1–3 min). Atualize a página para ver os novos sinais.")


@router.post("/radar/signals/{sid}/discard")
def discard_signal(sid: int, db: Session = Depends(get_db)):
    s = get_or_404(db, TrendSignal, sid)
    s.status = "descartado"
    db.commit()
    return redirect("/radar", ok="Sinal descartado.")


@router.post("/radar/signals/{sid}/promote")
async def promote_signal(sid: int, request: Request, db: Session = Depends(get_db)):
    s = get_or_404(db, TrendSignal, sid)
    data = await form_data(request)
    channel_id = int(data.get("channel_id") or s.channel_id or 0)
    if not channel_id or not db.get(Channel, channel_id):
        return redirect("/radar", err="Escolha o canal antes de promover o sinal.")
    opp = Opportunity(channel_id=channel_id, subject=s.title[:300],
                      why_interest=s.summary, urgency="alta" if s.source == "google_trends" else "media")
    opp.evidence.append(Evidence(source=s.source, url=s.url or "", note=s.summary[:500], metrics=s.metrics))
    for n in (s.metrics or {}).get("news", [])[:3]:
        if n.get("url") and n["url"] != s.url:
            opp.evidence.append(Evidence(source="google_trends", url=n["url"], note=f"Notícia associada: {n.get('title', '')}",
                                         metrics={"approx_traffic": s.metrics.get("approx_traffic", "")}))
    _recompute(opp)
    db.add(opp)
    s.status = "promovido"
    db.commit()
    return redirect(f"/opportunities/{opp.id}", ok="Oportunidade criada. Complete o ângulo e a pontuação.")


def _has_evidence(opp: Opportunity) -> bool:
    return any(e.url for e in opp.evidence)


def _recompute(opp: Opportunity) -> None:
    has_ev = _has_evidence(opp)
    scores = scoring.clamp_scores({k: getattr(opp, k) for k in scoring.CRITERIA}, has_ev)
    for k, v in scores.items():
        setattr(opp, k, v)
    opp.score_total = scoring.total(scores)
    opp.category = scoring.categorize(opp.score_total, has_ev, opp.urgency, opp.evergreen, opp.saturated)


@router.get("/opportunities")
def opportunities(request: Request, channel: str = "", category: str = "", status: str = "aberta",
                  db: Session = Depends(get_db)):
    q = select(Opportunity)
    if status:
        q = q.where(Opportunity.status == status)
    if channel:
        q = q.where(Opportunity.channel_id == int(channel))
    if category:
        q = q.where(Opportunity.category == category)
    opps = list(db.scalars(q.order_by(Opportunity.score_total.desc(), Opportunity.id.desc())))
    channels = list(db.scalars(select(Channel).order_by(Channel.id)))
    return render(request, "opportunities.html", opps=opps, channels=channels,
                  f={"channel": channel, "category": category, "status": status})


@router.get("/opportunities/new")
def new_opportunity(request: Request, db: Session = Depends(get_db)):
    channels = list(db.scalars(select(Channel).where(Channel.active.is_(True))))
    return render(request, "opportunity_form.html", opp=None, channels=channels, suggestion=None,
                  criteria=scoring.CRITERIA)


@router.post("/opportunities/new")
async def create_opportunity(request: Request, db: Session = Depends(get_db)):
    data = await form_data(request)
    try:
        form = OpportunityForm(**form_bools(data, "evergreen", "saturated"))
        ev = EvidenceForm(url=data["evidence_url"], note=data.get("evidence_note", "")) if data.get("evidence_url") else None
    except ValidationError as e:
        return redirect("/opportunities/new", err=errors_to_text(e))
    opp = Opportunity()
    _apply(opp, form)
    if ev:
        opp.evidence.append(Evidence(source="manual", url=ev.url, note=ev.note))
    _recompute(opp)
    db.add(opp)
    db.commit()
    return redirect(f"/opportunities/{opp.id}", ok="Oportunidade criada.")


def _apply(opp: Opportunity, form: OpportunityForm) -> None:
    d = form.model_dump()
    opp.hooks = [h for h in (d.pop("hook_1"), d.pop("hook_2"), d.pop("hook_3")) if h]
    for k, v in d.items():
        setattr(opp, k, v)


@router.get("/opportunities/{oid}")
def edit_opportunity(oid: int, request: Request, db: Session = Depends(get_db)):
    opp = get_or_404(db, Opportunity, oid)
    channels = list(db.scalars(select(Channel)))
    suggestion = scoring.suggest_interest([(e.source, e.metrics or {}) for e in opp.evidence if e.url])
    return render(request, "opportunity_form.html", opp=opp, channels=channels, suggestion=suggestion,
                  criteria=scoring.CRITERIA)


@router.post("/opportunities/{oid}")
async def save_opportunity(oid: int, request: Request, db: Session = Depends(get_db)):
    opp = get_or_404(db, Opportunity, oid)
    data = await form_data(request)
    try:
        form = OpportunityForm(**form_bools(data, "evergreen", "saturated"))
    except ValidationError as e:
        return redirect(f"/opportunities/{oid}", err=errors_to_text(e))
    _apply(opp, form)
    _recompute(opp)
    db.commit()
    note = None if _has_evidence(opp) else "Sem evidência: 'interesse atual' foi zerado."
    return redirect(f"/opportunities/{oid}", ok=f"Salvo. Score {opp.score_total} — {opp.category}.", err=note)


@router.post("/opportunities/{oid}/evidence")
async def add_evidence(oid: int, request: Request, db: Session = Depends(get_db)):
    opp = get_or_404(db, Opportunity, oid)
    data = await form_data(request)
    try:
        ev = EvidenceForm(**data)
    except ValidationError as e:
        return redirect(f"/opportunities/{oid}", err=errors_to_text(e))
    opp.evidence.append(Evidence(source="manual", url=ev.url, note=ev.note))
    _recompute(opp)
    db.commit()
    return redirect(f"/opportunities/{oid}", ok="Evidência adicionada.")


@router.post("/opportunities/{oid}/discard")
def discard_opportunity(oid: int, db: Session = Depends(get_db)):
    opp = get_or_404(db, Opportunity, oid)
    opp.status = "descartada"
    db.commit()
    return redirect("/opportunities", ok="Oportunidade descartada.")


@router.post("/opportunities/{oid}/to-pauta")
def to_pauta(oid: int, db: Session = Depends(get_db)):
    opp = get_or_404(db, Opportunity, oid)
    pauta = Pauta(channel_id=opp.channel_id, opportunity_id=opp.id, title=opp.suggested_title or opp.subject,
                  angle=opp.angle, format=opp.format, status="pesquisa",
                  priority=1 if opp.category == "EXPLOSIVO" else 2 if opp.category == "ALTO_POTENCIAL" else 3,
                  notes=f"Origem: oportunidade #{opp.id} ({opp.category}, score {opp.score_total}).")
    db.add(pauta)
    for h in opp.hooks:
        pauta.hooks.append(Hook(text=h, origin="radar", lint_flags=lint_hook(h)))
    opp.status = "virou_pauta"
    db.commit()
    return redirect(f"/pautas/{pauta.id}", ok="Pauta criada a partir da oportunidade.")
