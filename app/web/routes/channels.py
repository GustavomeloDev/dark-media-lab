from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Channel, Pauta
from app.schemas import ChannelForm, errors_to_text, form_bools
from app.web.deps import form_data, get_db, get_or_404, redirect, render

router = APIRouter()


@router.get("/channels")
def list_channels(request: Request, db: Session = Depends(get_db)):
    channels = list(db.scalars(select(Channel).order_by(Channel.id)))
    counts = dict(db.execute(select(Pauta.channel_id, func.count()).group_by(Pauta.channel_id)).all())
    return render(request, "channels.html", channels=channels, counts=counts)


@router.get("/channels/new")
def new_channel(request: Request):
    return render(request, "channel_form.html", ch=None)


@router.post("/channels/new")
async def create_channel(request: Request, db: Session = Depends(get_db)):
    data = form_bools(await form_data(request), "requires_claim_classification", "active")
    try:
        form = ChannelForm(**data)
    except ValidationError as e:
        return redirect("/channels/new", err=errors_to_text(e))
    if db.scalar(select(Channel).where(Channel.slug == form.slug)):
        return redirect("/channels/new", err="Já existe um canal com esse identificador.")
    ch = Channel(**form.model_dump())
    db.add(ch)
    db.commit()
    return redirect(f"/channels/{ch.id}", ok="Canal criado.")


@router.get("/channels/{cid}")
def edit_channel(cid: int, request: Request, db: Session = Depends(get_db)):
    return render(request, "channel_form.html", ch=get_or_404(db, Channel, cid))


@router.post("/channels/{cid}")
async def save_channel(cid: int, request: Request, db: Session = Depends(get_db)):
    ch = get_or_404(db, Channel, cid)
    data = form_bools(await form_data(request), "requires_claim_classification", "active")
    try:
        form = ChannelForm(**data)
    except ValidationError as e:
        return redirect(f"/channels/{cid}", err=errors_to_text(e))
    other = db.scalar(select(Channel).where(Channel.slug == form.slug, Channel.id != cid))
    if other:
        return redirect(f"/channels/{cid}", err="Identificador já usado por outro canal.")
    for k, v in form.model_dump().items():
        setattr(ch, k, v)
    db.commit()
    return redirect(f"/channels/{cid}", ok="Canal salvo.")
