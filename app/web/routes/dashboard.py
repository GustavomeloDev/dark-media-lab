from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CalendarEntry, Channel, Opportunity, Pauta, RunLog, Script, TrendSignal
from app.web.deps import get_db, get_settings, render

router = APIRouter()


@router.get("/")
def dashboard(request: Request, db: Session = Depends(get_db), settings=Depends(get_settings)):
    channels = list(db.scalars(select(Channel).order_by(Channel.id)))
    pauta_counts = {(c, s): n for c, s, n in db.execute(
        select(Pauta.channel_id, Pauta.status, func.count()).group_by(Pauta.channel_id, Pauta.status))}
    channel_totals: dict[int, int] = {}
    for (cid, _), n in pauta_counts.items():
        channel_totals[cid] = channel_totals.get(cid, 0) + n
    now = datetime.now()
    upcoming = list(db.scalars(
        select(CalendarEntry).where(CalendarEntry.scheduled_at >= now - timedelta(hours=1),
                                    CalendarEntry.scheduled_at <= now + timedelta(days=14),
                                    CalendarEntry.status != "cancelado")
        .order_by(CalendarEntry.scheduled_at).limit(12)))
    top_opps = list(db.scalars(select(Opportunity).where(Opportunity.status == "aberta")
                               .order_by(Opportunity.score_total.desc()).limit(8)))
    review_scripts = list(db.scalars(select(Script).where(Script.status == "revisao").order_by(Script.updated_at.desc())))
    pending_approval = list(db.scalars(select(CalendarEntry).where(CalendarEntry.status == "pronto")))
    new_signals = db.scalar(select(func.count()).select_from(TrendSignal).where(TrendSignal.status == "novo")) or 0
    last_run = db.scalar(select(RunLog).where(RunLog.kind == "radar_collect").order_by(RunLog.id.desc()).limit(1))
    totals = {
        "pautas": db.scalar(select(func.count()).select_from(Pauta)) or 0,
        "scripts": db.scalar(select(func.count()).select_from(Script)) or 0,
        "approved": db.scalar(select(func.count()).select_from(Script).where(Script.status == "aprovado")) or 0,
        "published": db.scalar(select(func.count()).select_from(CalendarEntry).where(CalendarEntry.status == "publicado")) or 0,
    }
    return render(request, "dashboard.html", channels=channels, pauta_counts=pauta_counts, channel_totals=channel_totals, upcoming=upcoming,
                  top_opps=top_opps, review_scripts=review_scripts, pending_approval=pending_approval,
                  new_signals=new_signals, last_run=last_run, totals=totals, settings=settings)
