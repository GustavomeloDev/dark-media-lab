"""Persistência de ganchos, roteiros e cenas a partir dos dados validados.

As funções `stage_*` só adicionam os registros à sessão, sem commit: quem chama decide a
transação (o pacote JSON grava tudo ou nada). As demais fazem commit ao final."""
from sqlalchemy.orm import Session

from app.domain.hooks import lint_hook
from app.domain.scripts import PRESETS, build_skeleton
from app.models import Claim, Hook, Opportunity, Pauta, Scene, Script
from app.services.generation import ScriptPayload

SCENE_FIELDS = ("narration", "on_screen_text", "retention_reason", "visual_description", "image_prompt",
                "video_prompt", "camera", "sfx", "transition")


def pauta_key(channel_id: int, title: str) -> tuple[int, str]:
    """Identidade de uma pauta nas importações: mesmo canal + mesmo título. A comparação é feita
    aqui, no Python: o lower() do SQLite só converte letras ASCII ("É" e "é" ficariam diferentes)."""
    return channel_id, title.strip().lower()


def fields_from_opportunity(opp: Opportunity) -> dict:
    """O que toda pauta criada a partir de uma oportunidade recebe dela."""
    return {"opportunity_id": opp.id,
            "priority": 1 if opp.category == "EXPLOSIVO" else 2 if opp.category == "ALTO_POTENCIAL" else 3,
            "notes": f"Origem: oportunidade #{opp.id} ({opp.category}, score {opp.score_total})."}


def stage_hooks(db: Session, pauta: Pauta, items: list[tuple[str, str]], origin: str) -> list[Hook]:
    existing = {h.text.strip().lower() for h in pauta.hooks}
    created = []
    for text, structure in items:
        t = text.strip()
        if not t or t.lower() in existing:
            continue
        existing.add(t.lower())
        h = Hook(pauta=pauta, text=t, structure=structure, origin=origin, lint_flags=lint_hook(t, structure))
        db.add(h)
        created.append(h)
    return created


def add_hooks(db: Session, pauta: Pauta, items: list[tuple[str, str]], origin: str) -> list[Hook]:
    created = stage_hooks(db, pauta, items, origin)
    db.commit()
    return created


def create_template_script(db: Session, pauta: Pauta, preset_key: str, wps: float) -> Script:
    if preset_key not in PRESETS:
        raise ValueError("Duração inválida.")
    chosen = next((h for h in pauta.hooks if h.selected), None)
    script = Script(pauta=pauta, duration_preset=preset_key, title=pauta.title, origin="template",
                    words_per_second=wps, hooks=[h.text for h in pauta.hooks][:10])
    for i, d in enumerate(build_skeleton(preset_key, chosen.text if chosen else "", pauta.fact_lines, wps)):
        script.scenes.append(Scene(position=i, beat=d.beat, target_seconds=d.target_seconds,
                                   **{f: getattr(d, f) for f in SCENE_FIELDS}))
    db.add(script)
    db.commit()
    return script


def stage_script(db: Session, pauta: Pauta, preset_key: str, payload: ScriptPayload,
                 origin: str, wps: float) -> Script:
    if preset_key not in PRESETS:
        raise ValueError("Duração inválida.")
    script = Script(pauta=pauta, duration_preset=preset_key, origin=origin, words_per_second=wps,
                    title=payload.title, alt_titles=payload.alt_titles[:5], hooks=payload.hooks[:10],
                    cta=payload.cta, description=payload.description, hashtags=payload.hashtags,
                    pinned_comment=payload.pinned_comment, music=payload.music, editing_notes=payload.editing_notes)
    for i, sc in enumerate(payload.scenes):
        script.scenes.append(Scene(position=i, beat=sc.beat, target_seconds=sc.target_seconds,
                                   **{f: getattr(sc, f) for f in SCENE_FIELDS}))
    db.add(script)
    # Afirmações entram NÃO verificadas: checagem é humana.
    known = {c.text.strip().lower() for c in pauta.claims}
    for c in payload.claims:
        if c.text.strip().lower() not in known:
            db.add(Claim(pauta=pauta, text=c.text.strip(), kind=c.kind, verified=False))
    return script


def create_script_from_payload(db: Session, pauta: Pauta, preset_key: str, payload: ScriptPayload,
                               origin: str, wps: float) -> Script:
    script = stage_script(db, pauta, preset_key, payload, origin, wps)
    db.commit()
    return script
