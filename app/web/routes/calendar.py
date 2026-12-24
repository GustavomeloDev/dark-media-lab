import calendar as pycal
from datetime import date, datetime

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import pipeline
from app.models import CalendarEntry, Pauta, Script
from app.schemas import CalendarForm, CalendarStatusForm, errors_to_text
from app.web.deps import form_data, get_db, get_or_404, redirect, render

router = APIRouter()


def _month(month: str) -> date:
    try:
        y, m = (int(x) for x in month.split("-"))
        return date(y, m, 1)
    except (ValueError, AttributeError):
        t = date.today()
        return date(t.year, t.month, 1)


@router.get("/calendar")
def calendar_view(request: Request, month: str = "", db: Session = Depends(get_db)):
    first = _month(month)
    last_day = pycal.monthrange(first.year, first.month)[1]
    start, end = datetime(first.year, first.month, 1), datetime(first.year, first.month, last_day, 23, 59, 59)
    entries = list(db.scalars(select(CalendarEntry).where(CalendarEntry.scheduled_at.between(start, end))
                              .order_by(CalendarEntry.scheduled_at)))
    by_day: dict[int, list] = {}
    for e in entries:
        by_day.setdefault(e.scheduled_at.day, []).append(e)
    weeks = pycal.Calendar(firstweekday=0).monthdayscalendar(first.year, first.month)
    prev_m = date(first.year - (first.month == 1), (first.month - 2) % 12 + 1, 1)
    next_m = date(first.year + (first.month == 12), first.month % 12 + 1, 1)
    pautas = list(db.scalars(select(Pauta).where(Pauta.status != "arquivada").order_by(Pauta.title)))
    return render(request, "calendar.html", first=first, weeks=weeks, by_day=by_day, entries=entries,
                  prev_m=prev_m, next_m=next_m, pautas=pautas, today=date.today())


def _validate_script(db: Session, form: CalendarForm) -> str | None:
    if form.script_id:
        s = db.get(Script, form.script_id)
        if not s or s.pauta_id != form.pauta_id:
            return "O roteiro escolhido não pertence a esta pauta."
    return None


@router.post("/calendar/new")
async def create_entry(request: Request, db: Session = Depends(get_db)):
    data = await form_data(request)
    try:
        form = CalendarForm(**data)
    except ValidationError as e:
        return redirect("/calendar", err=errors_to_text(e))
    pauta = db.get(Pauta, form.pauta_id)
    if not pauta:
        return redirect("/calendar", err="Pauta inválida.")
    if err := _validate_script(db, form):
        return redirect("/calendar", err=err)
    e = CalendarEntry(pauta_id=form.pauta_id, script_id=form.script_id, platform=form.platform,
                      scheduled_at=form.scheduled_at, platform_title=form.platform_title,
                      platform_caption=form.platform_caption, notes=form.notes)
    db.add(e)
    if pauta.status in ("ideia", "pesquisa", "roteiro", "producao", "aprovacao"):
        pauta.status = "agendada"
    db.commit()
    return redirect(f"/calendar/{e.id}", ok="Publicação planejada.")


@router.get("/calendar/{eid}")
def entry_detail(eid: int, request: Request, db: Session = Depends(get_db)):
    e = get_or_404(db, CalendarEntry, eid)
    siblings = list(db.scalars(select(CalendarEntry).where(CalendarEntry.pauta_id == e.pauta_id)))
    return render(request, "calendar_entry.html", e=e, kit=pipeline.publish_kit(e),
                  with_tags=pipeline.caption_with_hashtags, warnings=pipeline.duplicate_title_warnings(e, siblings),
                  blockers_approve=pipeline.calendar_transition_blockers(e, "aprovado"))


@router.post("/calendar/{eid}")
async def save_entry(eid: int, request: Request, db: Session = Depends(get_db)):
    e = get_or_404(db, CalendarEntry, eid)
    data = await form_data(request)
    data["pauta_id"] = e.pauta_id
    try:
        form = CalendarForm(**data)
    except ValidationError as ex:
        return redirect(f"/calendar/{eid}", err=errors_to_text(ex))
    if err := _validate_script(db, form):
        return redirect(f"/calendar/{eid}", err=err)
    changed = (form.platform_title != e.platform_title or form.platform_caption != e.platform_caption
               or form.script_id != e.script_id)
    e.script_id, e.platform, e.scheduled_at = form.script_id, form.platform, form.scheduled_at
    e.platform_title, e.platform_caption, e.notes = form.platform_title, form.platform_caption, form.notes
    msg = "Salvo."
    if changed and e.status == "aprovado":
        e.status = "pronto"
        msg = "Salvo. Conteúdo alterado: voltou para 'pronto' e precisa de nova aprovação."
    db.commit()
    return redirect(f"/calendar/{eid}", ok=msg)


@router.post("/calendar/{eid}/status")
async def entry_status(eid: int, request: Request, db: Session = Depends(get_db)):
    e = get_or_404(db, CalendarEntry, eid)
    try:
        form = CalendarStatusForm(**(await form_data(request)))
    except ValidationError as ex:
        return redirect(f"/calendar/{eid}", err=errors_to_text(ex))
    if form.published_url:
        if not form.published_url.startswith(("http://", "https://")):
            return redirect(f"/calendar/{eid}", err="Link de publicação inválido.")
        e.published_url = form.published_url
    blockers = pipeline.calendar_transition_blockers(e, form.status)
    if blockers:
        return redirect(f"/calendar/{eid}", err="Bloqueado: " + " ".join(blockers))
    e.status = form.status
    if form.status == "publicado":
        e.pauta.status = "publicada"
    db.commit()
    return redirect(f"/calendar/{eid}", ok=f"Status: {e.status}.")


@router.post("/calendar/{eid}/delete")
def delete_entry(eid: int, db: Session = Depends(get_db)):
    e = get_or_404(db, CalendarEntry, eid)
    month = e.scheduled_at.strftime("%Y-%m")
    db.delete(e)
    db.commit()
    return redirect(f"/calendar?month={month}", ok="Item removido do calendário.")
