from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import captions, pipeline
from app.domain.production import production_warnings
from app.domain.scripts import PRESETS, check_script, estimate_seconds
from app.integrations.base import IntegrationError
from app.integrations.llm import get_provider
from app.models import Pauta, RunLog, Scene, Script, utcnow
from app.services.content import SCENE_FIELDS, create_script_from_payload, create_template_script
from app.services import production
from app.services.generation import SCRIPT_SCHEMA, SYSTEM_PROMPT, ScriptPayload, manual_prompt, parse_payload, script_prompt
from app.security import MAX_IMPORT_BYTES
from app.web.deps import form_data, get_db, get_or_404, get_settings, redirect, render

router = APIRouter()


def _advance_pauta(p: Pauta) -> None:
    if p.status in ("ideia", "pesquisa"):
        p.status = "roteiro"


@router.get("/scripts")
def list_scripts(request: Request, status: str = "", db: Session = Depends(get_db)):
    stmt = select(Script)
    if status:
        stmt = stmt.where(Script.status == status)
    scripts = list(db.scalars(stmt.order_by(Script.updated_at.desc())))
    return render(request, "scripts.html", scripts=scripts, presets=PRESETS, f={"status": status})


@router.get("/pautas/{pid}/scripts/new")
def new_script(pid: int, request: Request, preset: str = "45-60s", db: Session = Depends(get_db),
               settings=Depends(get_settings)):
    p = get_or_404(db, Pauta, pid)
    preset = preset if preset in PRESETS else "45-60s"
    chosen = next((h for h in p.hooks if h.selected), None)
    prompt = manual_prompt(script_prompt(p, preset, settings.words_per_second, chosen.text if chosen else ""))
    return render(request, "script_new.html", pauta=p, presets=PRESETS, preset=preset, chosen=chosen,
                  prompt=prompt, llm_enabled=settings.llm_enabled)


@router.post("/pautas/{pid}/scripts/template")
async def script_template(pid: int, request: Request, db: Session = Depends(get_db), settings=Depends(get_settings)):
    p = get_or_404(db, Pauta, pid)
    data = await form_data(request)
    try:
        s = create_template_script(db, p, data.get("preset", ""), settings.words_per_second)
    except ValueError as e:
        return redirect(f"/pautas/{pid}/scripts/new", err=str(e))
    _advance_pauta(p)
    db.commit()
    return redirect(f"/scripts/{s.id}", ok="Esqueleto criado. Preencha as batidas marcadas com [ ].")


@router.post("/pautas/{pid}/scripts/ai")
async def script_ai(pid: int, request: Request, db: Session = Depends(get_db), settings=Depends(get_settings)):
    p = get_or_404(db, Pauta, pid)
    data = await form_data(request)
    preset = data.get("preset", "")
    if preset not in PRESETS:
        return redirect(f"/pautas/{pid}/scripts/new", err="Duração inválida.")
    chosen = next((h for h in p.hooks if h.selected), None)
    run = RunLog(kind="llm_script", detail=f"pauta={pid} preset={preset}")
    db.add(run)
    db.commit()
    try:
        raw = get_provider(settings).generate_json(
            SYSTEM_PROMPT, script_prompt(p, preset, settings.words_per_second, chosen.text if chosen else ""), SCRIPT_SCHEMA)
        payload = parse_payload(ScriptPayload, raw)
    except (IntegrationError, ValueError) as e:
        run.finished_at, run.ok, run.detail = utcnow(), False, f"pauta={pid} erro={e}"
        db.commit()
        return redirect(f"/pautas/{pid}/scripts/new?preset={preset}", err=str(e))
    s = create_script_from_payload(db, p, preset, payload, "ia", settings.words_per_second)
    _advance_pauta(p)
    run.finished_at, run.ok, run.detail = utcnow(), True, f"pauta={pid} script={s.id}"
    db.commit()
    return redirect(f"/scripts/{s.id}", ok="Roteiro gerado por IA. Afirmações foram enviadas para checagem.")


@router.post("/pautas/{pid}/scripts/import")
async def script_import(pid: int, request: Request, db: Session = Depends(get_db), settings=Depends(get_settings)):
    p = get_or_404(db, Pauta, pid)
    data = await form_data(request)
    preset = data.get("preset", "")
    if len(data.get("payload", "").encode("utf-8")) > MAX_IMPORT_BYTES:
        return redirect(f"/pautas/{pid}/scripts/new?preset={preset}", err="JSON grande demais: o limite de importação é 2 MB. Nada foi importado.")
    try:
        if preset not in PRESETS:
            raise ValueError("Duração inválida.")
        payload = parse_payload(ScriptPayload, data.get("payload", ""))
    except ValueError as e:
        return redirect(f"/pautas/{pid}/scripts/new?preset={preset}", err=str(e))
    s = create_script_from_payload(db, p, preset, payload, "importado", settings.words_per_second)
    _advance_pauta(p)
    db.commit()
    return redirect(f"/scripts/{s.id}", ok="Roteiro importado e validado.")


@router.get("/scripts/{sid}")
def edit_script(sid: int, request: Request, db: Session = Depends(get_db)):
    s = get_or_404(db, Script, sid)
    wps = s.words_per_second
    est = {sc.id: estimate_seconds(sc.narration, wps) for sc in s.scenes}
    return render(request, "script_edit.html", script=s, preset=PRESETS[s.duration_preset], est=est,
                  total_est=sum(est.values()), warnings=check_script(s.scenes, s.duration_preset, wps),
                  blockers=pipeline.script_approval_blockers(s), order_blockers=production.order_blockers(s),
                  production_warnings=production_warnings(s.scenes))


def _lines(v: str) -> list[str]:
    return [l.strip() for l in (v or "").splitlines() if l.strip()]


def _apply_form(s: Script, data: dict) -> bool:
    """Aplica o formulário do editor. Retorna True se a aprovação foi invalidada."""
    if not data:
        return False
    s.title = (data.get("title") or s.title)[:300]
    s.alt_titles = _lines(data.get("alt_titles", ""))[:5]
    s.hooks = _lines(data.get("hooks", ""))[:10]
    for f in ("cta", "description", "pinned_comment", "music", "editing_notes"):
        setattr(s, f, data.get(f, ""))
    s.hashtags = ["#" + t.lstrip("#") for t in data.get("hashtags", "").replace(",", " ").split() if t.lstrip("#")][:15]
    for sc in s.scenes:
        for f in SCENE_FIELDS + ("beat",):
            key = f"scene-{sc.id}-{f}"
            if key in data:
                setattr(sc, f, data[key])
        try:
            sc.target_seconds = float(data.get(f"scene-{sc.id}-target_seconds", sc.target_seconds) or 0)
        except ValueError:
            pass
    return _invalidate(s)


def _invalidate(s: Script) -> bool:
    """Qualquer alteração em roteiro aprovado exige nova aprovação humana."""
    if s.status == "aprovado":
        s.status, s.approved_at, s.approved_by = "revisao", None, ""
        return True
    return False


@router.post("/scripts/{sid}")
async def save_script(sid: int, request: Request, db: Session = Depends(get_db)):
    s = get_or_404(db, Script, sid)
    invalidated = _apply_form(s, await form_data(request))
    db.commit()
    msg = ("Roteiro salvo. Como foi alterado, voltou para revisão (nova aprovação necessária)."
           if invalidated else "Roteiro salvo.")
    return redirect(f"/scripts/{sid}", ok=msg)


@router.post("/scripts/{sid}/scenes/add")
async def add_scene(sid: int, request: Request, db: Session = Depends(get_db)):
    s = get_or_404(db, Script, sid)
    _apply_form(s, await form_data(request))  # não perde o que estava sendo editado
    s.scenes.append(Scene(position=len(s.scenes), beat="Nova cena"))
    _invalidate(s)
    db.commit()
    return redirect(f"/scripts/{sid}#cenas", ok="Alterações salvas e cena adicionada.")


@router.post("/scenes/{scid}/delete")
async def delete_scene(scid: int, request: Request, db: Session = Depends(get_db)):
    sc = get_or_404(db, Scene, scid)
    s = sc.script
    _apply_form(s, await form_data(request))
    s.scenes.remove(sc)
    db.flush()
    for i, other in enumerate(sorted(s.scenes, key=lambda x: x.position)):
        other.position = i
    _invalidate(s)
    db.commit()
    return redirect(f"/scripts/{s.id}#cenas", ok="Alterações salvas e cena removida.")


@router.post("/scripts/{sid}/status")
async def script_status(sid: int, request: Request, db: Session = Depends(get_db)):
    s = get_or_404(db, Script, sid)
    data = await form_data(request)
    new = data.get("status", "")
    if new == "aprovado":
        blockers = pipeline.script_approval_blockers(s)
        approver = data.get("approved_by", "").strip()
        if not approver:
            blockers.append("Informe quem está aprovando.")
        if blockers:
            return redirect(f"/scripts/{sid}", err="Aprovação bloqueada: " + " ".join(blockers))
        s.status, s.approved_at, s.approved_by = "aprovado", utcnow(), approver
        if s.pauta.status in ("ideia", "pesquisa", "roteiro"):
            s.pauta.status = "producao"
    elif new in ("rascunho", "revisao"):
        s.status, s.approved_at, s.approved_by = new, None, ""
    else:
        return redirect(f"/scripts/{sid}", err="Status inválido.")
    db.commit()
    return redirect(f"/scripts/{sid}", ok=f"Status: {s.status}.")


@router.post("/scripts/{sid}/delete")
def delete_script(sid: int, db: Session = Depends(get_db)):
    s = get_or_404(db, Script, sid)
    pid = s.pauta_id
    db.delete(s)
    db.commit()
    return redirect(f"/pautas/{pid}", ok="Roteiro excluído.")


@router.get("/scripts/{sid}/pedido.json")
def production_order(sid: int, db: Session = Depends(get_db)):
    # Transação de leitura: situação, bloqueios e conteúdo saem do mesmo instante do banco. Sem o
    # BEGIN, cada SELECT veria um momento diferente e outra gravação poderia entrar no meio.
    db.connection().exec_driver_sql("BEGIN")
    try:
        s = get_or_404(db, Script, sid)
        if blockers := production.order_blockers(s):
            return redirect(f"/scripts/{sid}", err="Pedido não gerado. " + " ".join(blockers))
        body = production.order_bytes(s)
    finally:
        db.rollback()  # nada foi gravado; libera a leitura antes de responder
    return Response(body, media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="pedido-{sid}.json"'})


@router.get("/scripts/{sid}/export.srt", response_class=PlainTextResponse)
def export_srt(sid: int, db: Session = Depends(get_db)):
    s = get_or_404(db, Script, sid)
    srt = captions.to_srt(captions.build_cues([sc.narration for sc in s.scenes], s.words_per_second))
    return PlainTextResponse(srt, headers={"Content-Disposition": f"attachment; filename=roteiro-{sid}.srt"})


@router.get("/scripts/{sid}/export.md", response_class=PlainTextResponse)
def export_md(sid: int, db: Session = Depends(get_db)):
    s = get_or_404(db, Script, sid)
    p = s.pauta
    out = [f"# {s.title}", "", f"- Canal: {p.channel.name}", f"- Duração: {PRESETS[s.duration_preset].label}",
           f"- Status: {s.status}" + (f" (aprovado por {s.approved_by} em {s.approved_at:%d/%m/%Y %H:%M} UTC)" if s.approved_at else ""),
           "", "## Títulos alternativos", *[f"- {t}" for t in s.alt_titles], "", "## Ganchos", *[f"{i}. {h}" for i, h in enumerate(s.hooks, 1)],
           "", "## Narração completa", "", " ".join(sc.narration for sc in s.scenes), "", "## Cenas"]
    for sc in s.scenes:
        out += ["", f"### {sc.position + 1}. {sc.beat} (~{sc.target_seconds:g}s)", f"**Narração:** {sc.narration}",
                f"**Texto na tela:** {sc.on_screen_text}", f"**Retenção:** {sc.retention_reason}",
                f"**Visual:** {sc.visual_description}", f"**Prompt de imagem:** {sc.image_prompt}",
                f"**Prompt de vídeo:** {sc.video_prompt}", f"**Câmera:** {sc.camera}", f"**SFX:** {sc.sfx}",
                f"**Transição:** {sc.transition}"]
    out += ["", "## Trilha sugerida", s.music, "", "## Direção de edição", s.editing_notes, "", "## CTA", s.cta,
            "", "## Descrição", s.description, "", "## Hashtags", " ".join(s.hashtags), "", "## Comentário fixado",
            s.pinned_comment, "", "## Fontes", *[f"- [{src.kind}] {src.title} {src.url}" for src in p.sources],
            "", "## Checagem de afirmações",
            *[f"- [{'x' if c.verified else ' '}] ({c.kind}) {c.text}" for c in p.claims]]
    return PlainTextResponse("\n".join(out), headers={"Content-Disposition": f"attachment; filename=roteiro-{sid}.md"})
