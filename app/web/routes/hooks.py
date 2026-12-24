import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.hooks import RATING_CRITERIA, STRUCTURES, generate_template_hooks, lint_hook
from app.integrations.base import IntegrationError
from app.integrations.llm import get_provider
from app.models import Channel, Hook, Pauta, RunLog, utcnow
from app.services.content import add_hooks
from app.services.generation import HOOKS_SCHEMA, SYSTEM_PROMPT, HooksPayload, hooks_prompt, manual_prompt, parse_payload
from app.security import MAX_IMPORT_BYTES
from app.web.deps import form_data, get_db, get_or_404, get_settings, redirect, render

router = APIRouter()
log = logging.getLogger(__name__)
PAUTAS_IN_RANKING = 30


def _ranked(hooks):
    return sorted(hooks, key=lambda h: (not h.selected, -(h.rating_total or -1), h.id))


@router.get("/pautas/{pid}/hooks")
def hooks_page(pid: int, request: Request, db: Session = Depends(get_db), settings=Depends(get_settings)):
    p = get_or_404(db, Pauta, pid)
    return render(request, "hooks.html", pauta=p, hooks=_ranked(p.hooks), structures=STRUCTURES,
                  criteria=RATING_CRITERIA, prompt=manual_prompt(hooks_prompt(p)), llm_enabled=settings.llm_enabled)


@router.post("/pautas/{pid}/hooks/template")
async def hooks_template(pid: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Pauta, pid)
    data = await form_data(request)
    try:
        variant = int(data.get("variant") or 0)
        drafts = generate_template_hooks(data.get("tema", ""), data.get("detalhe", ""), data.get("virada", ""), variant)
    except ValueError as e:
        return redirect(f"/pautas/{pid}/hooks", err=str(e))
    created = add_hooks(db, p, [(d.text, d.structure) for d in drafts], "template")
    return redirect(f"/pautas/{pid}/hooks", ok=f"{len(created)} rascunhos de gancho criados (revise antes de usar).")


@router.post("/pautas/{pid}/hooks/ai")
def hooks_ai(pid: int, db: Session = Depends(get_db), settings=Depends(get_settings)):
    p = get_or_404(db, Pauta, pid)
    run = RunLog(kind="llm_hooks", detail=f"pauta={pid}")
    db.add(run)
    db.commit()
    try:
        raw = get_provider(settings).generate_json(SYSTEM_PROMPT, hooks_prompt(p), HOOKS_SCHEMA)
        payload = parse_payload(HooksPayload, raw)
    except (IntegrationError, ValueError) as e:
        run.finished_at, run.ok, run.detail = utcnow(), False, f"pauta={pid} erro={e}"
        db.commit()
        return redirect(f"/pautas/{pid}/hooks", err=str(e))
    created = add_hooks(db, p, [(h.text, h.structure) for h in payload.hooks], "ia")
    run.finished_at, run.ok, run.detail = utcnow(), True, f"pauta={pid} ganchos={len(created)}"
    db.commit()
    return redirect(f"/pautas/{pid}/hooks", ok=f"{len(created)} ganchos gerados por IA (revise e avalie).")


@router.post("/pautas/{pid}/hooks/import")
async def hooks_import(pid: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Pauta, pid)
    data = await form_data(request)
    if len(data.get("payload", "").encode("utf-8")) > MAX_IMPORT_BYTES:
        return redirect(f"/pautas/{pid}/hooks", err="JSON grande demais: o limite de importação é 2 MB. Nada foi importado.")
    try:
        payload = parse_payload(HooksPayload, data.get("payload", ""))
    except ValueError as e:
        return redirect(f"/pautas/{pid}/hooks", err=str(e))
    created = add_hooks(db, p, [(h.text, h.structure) for h in payload.hooks], "ia")
    return redirect(f"/pautas/{pid}/hooks", ok=f"{len(created)} ganchos importados.")


@router.post("/pautas/{pid}/hooks/manual")
async def hooks_manual(pid: int, request: Request, db: Session = Depends(get_db)):
    p = get_or_404(db, Pauta, pid)
    data = await form_data(request)
    structure = data.get("structure") if data.get("structure") in STRUCTURES else "manual"
    created = add_hooks(db, p, [(data.get("text", ""), structure)], "manual")
    return redirect(f"/pautas/{pid}/hooks", ok="Gancho adicionado." if created else None,
                    err=None if created else "Texto vazio ou repetido.")


@router.post("/hooks/{hid}/edit")
async def edit_hook(hid: int, request: Request, db: Session = Depends(get_db)):
    h = get_or_404(db, Hook, hid)
    data = await form_data(request)
    if data.get("text"):
        h.text = data["text"]
        h.lint_flags = lint_hook(h.text, h.structure)
    for f in Hook.RATING_FIELDS:
        v = data.get(f, "")
        h_val = int(v) if v.isdigit() and 1 <= int(v) <= 5 else None
        setattr(h, f, h_val)
    db.commit()
    return redirect(f"/pautas/{h.pauta_id}/hooks", ok="Gancho atualizado.")


@router.post("/hooks/{hid}/select")
def select_hook(hid: int, db: Session = Depends(get_db)):
    h = get_or_404(db, Hook, hid)
    for other in h.pauta.hooks:
        other.selected = other.id == h.id and not h.selected
    db.commit()
    return redirect(f"/pautas/{h.pauta_id}/hooks", ok="Seleção atualizada.")


@router.post("/hooks/{hid}/delete")
def delete_hook(hid: int, db: Session = Depends(get_db)):
    h = get_or_404(db, Hook, hid)
    pid = h.pauta_id
    db.delete(h)
    db.commit()
    return redirect(f"/pautas/{pid}/hooks", ok="Gancho removido.")


@router.get("/hooks")
def hooks_ranking(request: Request, channel: str = "", db: Session = Depends(get_db)):
    stmt = select(Hook).join(Pauta)
    if channel:
        stmt = stmt.where(Pauta.channel_id == int(channel))
    hooks = [h for h in db.scalars(stmt) if h.rating_total is not None]
    hooks.sort(key=lambda h: -h.rating_total)
    by_structure: dict[str, list[int]] = {}
    for h in hooks:
        by_structure.setdefault(h.structure, []).append(h.rating_total)
    structure_avg = sorted(((k, sum(v) / len(v), len(v)) for k, v in by_structure.items()), key=lambda x: -x[1])
    channels = list(db.scalars(select(Channel)))
    recent = select(Pauta).where(Pauta.status != "arquivada").order_by(Pauta.updated_at.desc(), Pauta.id.desc())
    if channel:
        recent = recent.where(Pauta.channel_id == int(channel))
    pautas = list(db.scalars(recent.limit(PAUTAS_IN_RANKING + 1)))  # uma a mais só para saber se há outras
    return render(request, "hooks_ranking.html", pautas=pautas[:PAUTAS_IN_RANKING],
                  more_pautas=len(pautas) > PAUTAS_IN_RANKING, hooks=hooks[:100], structure_avg=structure_avg,
                  structures=STRUCTURES, channels=channels, f={"channel": channel})
