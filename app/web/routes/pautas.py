import csv
import io

from fastapi import APIRouter, Depends, Request, UploadFile
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.domain import facts
from app.domain.enums import FORMATS
from app.models import CalendarEntry, Channel, Claim, Pauta, Source
from app.schemas import ClaimForm, PautaForm, SourceForm, errors_to_text
from app.security import MAX_IMPORT_BYTES
from app.services.content import pauta_key
from app.web.deps import form_data, get_db, get_or_404, redirect, render

router = APIRouter()

CSV_FIELDS = ["canal_slug", "titulo", "angulo", "formato", "serie", "prioridade", "fatos"]


@router.get("/pautas")
def list_pautas(request: Request, channel: str = "", status: str = "", q: str = "", db: Session = Depends(get_db)):
    stmt = select(Pauta)
    if channel:
        stmt = stmt.where(Pauta.channel_id == int(channel))
    if status:
        stmt = stmt.where(Pauta.status == status)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Pauta.title.ilike(like), Pauta.angle.ilike(like), Pauta.series.ilike(like)))
    pautas = list(db.scalars(stmt.order_by(Pauta.priority, Pauta.updated_at.desc())))
    channels = list(db.scalars(select(Channel).order_by(Channel.id)))
    return render(request, "pautas.html", pautas=pautas, channels=channels, f={"channel": channel, "status": status, "q": q})


@router.get("/pautas/new")
def new_pauta(request: Request, channel: str = "", db: Session = Depends(get_db)):
    channels = list(db.scalars(select(Channel).where(Channel.active.is_(True))))
    return render(request, "pauta_form.html", pauta=None, channels=channels, default_channel=channel)


@router.post("/pautas/new")
async def create_pauta(request: Request, db: Session = Depends(get_db)):
    data = await form_data(request)
    try:
        form = PautaForm(**data)
    except ValidationError as e:
        return redirect("/pautas/new", err=errors_to_text(e))
    if not db.get(Channel, form.channel_id):
        return redirect("/pautas/new", err="Canal inválido.")
    p = Pauta(**form.model_dump())
    db.add(p)
    db.commit()
    return redirect(f"/pautas/{p.id}", ok="Pauta criada.")


@router.get("/pautas/export.csv")
def export_csv(db: Session = Depends(get_db)):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS + ["status"])
    w.writeheader()
    for p in db.scalars(select(Pauta).order_by(Pauta.id)):
        w.writerow({"canal_slug": p.channel.slug, "titulo": p.title, "angulo": p.angle, "formato": p.format,
                    "serie": p.series, "prioridade": p.priority, "fatos": " | ".join(p.fact_lines), "status": p.status})
    return Response(buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=pautas.csv"})


@router.post("/pautas/import")
async def import_csv(file: UploadFile, db: Session = Depends(get_db)):
    content = await file.read(MAX_IMPORT_BYTES + 1)  # nunca lê além do limite
    if len(content) > MAX_IMPORT_BYTES:
        return redirect("/pautas", err="Arquivo grande demais: o limite de importação é 2 MB. Nada foi importado.")
    raw = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    missing = {"canal_slug", "titulo"} - set(reader.fieldnames or [])
    if missing:
        return redirect("/pautas", err=f"CSV sem as colunas obrigatórias: {', '.join(sorted(missing))}.")
    channels = {c.slug: c for c in db.scalars(select(Channel))}
    existing = {pauta_key(p.channel_id, p.title) for p in db.scalars(select(Pauta))}
    created, skipped, errors = 0, 0, []
    for i, row in enumerate(reader, start=2):
        ch = channels.get((row.get("canal_slug") or "").strip())
        if not ch:
            errors.append(f"linha {i}: canal '{row.get('canal_slug')}' não existe")
            continue
        try:
            form = PautaForm(channel_id=ch.id, title=(row.get("titulo") or "").strip(),
                             angle=row.get("angulo") or "",
                             format=(row.get("formato") or "short_narrado").strip() or "short_narrado",
                             series=row.get("serie") or "",
                             priority=int(row.get("prioridade") or 3),
                             key_facts="\n".join(f.strip() for f in (row.get("fatos") or "").split("|") if f.strip()))
        except (ValidationError, ValueError) as e:
            errors.append(f"linha {i}: {errors_to_text(e) if isinstance(e, ValidationError) else e}")
            continue
        key = pauta_key(ch.id, form.title)
        if key in existing:
            skipped += 1
            continue
        existing.add(key)
        db.add(Pauta(**form.model_dump()))
        created += 1
    db.commit()
    return redirect("/pautas", ok=f"Importação: {created} criadas, {skipped} duplicadas ignoradas.",
                    err=("; ".join(errors[:5]) + (" …" if len(errors) > 5 else "")) if errors else None)


@router.get("/pautas/{pid}")
def pauta_detail(pid: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Pauta, pid)
    channels = list(db.scalars(select(Channel)))
    entries = list(db.scalars(select(CalendarEntry).where(CalendarEntry.pauta_id == pid).order_by(CalendarEntry.scheduled_at)))
    return render(request, "pauta_detail.html", pauta=p, channels=channels, entries=entries, formats=FORMATS,
                  labeled_facts=facts.labeled_facts(p))


@router.post("/pautas/{pid}")
async def update_pauta(pid: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Pauta, pid)
    data = await form_data(request)
    try:
        form = PautaForm(**data)
    except ValidationError as e:
        return redirect(f"/pautas/{pid}", err=errors_to_text(e))
    for k, v in form.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return redirect(f"/pautas/{pid}", ok="Pauta salva.")


@router.post("/pautas/{pid}/delete")
def delete_pauta(pid: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, Pauta, pid))
    db.commit()
    return redirect("/pautas", ok="Pauta excluída.")


@router.post("/pautas/{pid}/sources")
async def add_source(pid: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Pauta, pid)
    try:
        form = SourceForm(**(await form_data(request)))
    except ValidationError as e:
        return redirect(f"/pautas/{pid}#fontes", err=errors_to_text(e))
    p.sources.append(Source(**form.model_dump()))
    db.commit()
    return redirect(f"/pautas/{pid}#fontes", ok="Fonte adicionada.")


@router.post("/sources/{sid}/delete")
def delete_source(sid: int, db: Session = Depends(get_db)):
    s = get_or_404(db, Source, sid)
    pid = s.pauta_id
    db.delete(s)
    db.commit()
    return redirect(f"/pautas/{pid}#fontes", ok="Fonte removida.")


@router.post("/pautas/{pid}/claims")
async def add_claim(pid: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Pauta, pid)
    try:
        form = ClaimForm(**(await form_data(request)))
    except ValidationError as e:
        return redirect(f"/pautas/{pid}#checagem", err=errors_to_text(e))
    if form.source_id and not any(s.id == form.source_id for s in p.sources):
        return redirect(f"/pautas/{pid}#checagem", err="Fonte não pertence a esta pauta.")
    p.claims.append(Claim(**form.model_dump()))
    db.commit()
    return redirect(f"/pautas/{pid}#checagem", ok="Afirmação registrada (pendente de verificação).")


@router.post("/claims/{cid}/verify")
async def verify_claim(cid: int, request: Request, db: Session = Depends(get_db)):
    c = get_or_404(db, Claim, cid)
    data = await form_data(request)
    if data.get("source_id"):
        sid = int(data["source_id"])
        if not any(s.id == sid for s in c.pauta.sources):
            return redirect(f"/pautas/{c.pauta_id}#checagem", err="Fonte inválida.")
        c.source_id = sid
    if not c.verified and c.kind != "opiniao" and not c.source_id:
        return redirect(f"/pautas/{c.pauta_id}#checagem",
                        err="Para verificar uma afirmação factual, vincule uma fonte.")
    c.verified = not c.verified
    db.commit()
    return redirect(f"/pautas/{c.pauta_id}#checagem", ok="Checagem atualizada.")


@router.post("/claims/{cid}/delete")
def delete_claim(cid: int, db: Session = Depends(get_db)):
    c = get_or_404(db, Claim, cid)
    pid, text = c.pauta_id, c.text
    db.delete(c)
    db.flush()  # obtém a trava de escrita; só então relê a pauta e as outras afirmações
    p = db.get(Pauta, pid, populate_existing=True)
    remaining = list(db.scalars(select(Claim.text).where(Claim.pauta_id == pid)))
    p.key_facts, result = facts.remove_fact(p.key_facts, text, remaining)
    db.commit()
    msg = "Afirmação removida. " + {
        "removido": "O fato-chave correspondente também foi removido.",
        "mantido": "O fato-chave foi mantido, porque outra afirmação tem o mesmo texto.",
        "ausente": "Nenhum fato-chave tinha esse texto."}[result]
    if p.scripts:
        msg += " Os roteiros desta pauta não foram alterados e ainda podem conter a afirmação: revise-os."
    return redirect(f"/pautas/{pid}#checagem", ok=msg)
