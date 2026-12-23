"""Tela do pacote JSON: prompt para copiar, campo para colar, prévia e gravação.

Uma rota só, /pautas/pacote. Este módulo é registrado ANTES de `pautas`, para que o caminho não
seja confundido com /pautas/{pid}.
"""
import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.domain.hooks import STRUCTURES
from app.domain.scripts import PRESETS, estimate_seconds
from app.models import Channel, Opportunity
from app.security import MAX_IMPORT_BYTES
from app.services import package as pk
from app.web.deps import form_data, get_db, get_settings, redirect, render

router = APIRouter()
log = logging.getLogger(__name__)
PATH = "/pautas/pacote"
DEFAULT_PRESET = "45-60s"
MAX_THEME = 500


def _opportunity_id(value: str) -> int | None:
    """None = sem oportunidade; 0 = valor inválido (nenhuma oportunidade tem id 0)."""
    if not value:
        return None
    return int(value) if value.isascii() and value.isdigit() and len(value) < 19 else 0


def _page(request: Request, db: Session, settings, data: dict, *, status: int = 200, payload: str = "", error=None,
          preview=None):
    channels = list(db.scalars(select(Channel).where(Channel.active.is_(True)).order_by(Channel.id)))
    oid = _opportunity_id(data.get("oportunidade", ""))
    opp = db.get(Opportunity, oid) if oid else None
    if oid is not None and (opp is None or opp.status != "aberta") and error is None:
        reason = "não existe" if opp is None else "já virou pauta" if opp.status == "virou_pauta" else "foi descartada"
        error, status = pk.PackageError([f"Esta oportunidade {reason}. Abra a tela a partir de uma oportunidade aberta."]), 422
    channel = opp.channel if opp else next((c for c in channels if c.slug == data.get("canal")), channels[0] if channels else None)
    preset = data.get("duracao") if data.get("duracao") in PRESETS else DEFAULT_PRESET
    theme = data.get("tema", "")[:MAX_THEME]
    prompt = pk.package_prompt(channel, preset, settings.words_per_second, theme, opp) if channel else ""
    response = render(request, "package.html", channels=channels, channel=channel, presets=PRESETS, preset=preset,
                      theme=theme, opp=opp, oid=data.get("oportunidade", ""), prompt=prompt, payload=payload,
                      error=error, preview=preview, structures=STRUCTURES, max_theme=MAX_THEME)
    response.status_code = status
    return response


@router.get(PATH)
def package_page(request: Request, canal: str = "", duracao: str = "", tema: str = "", oportunidade: str = "",
                 db: Session = Depends(get_db), settings=Depends(get_settings)):
    return _page(request, db, settings, {"canal": canal, "duracao": duracao, "tema": tema, "oportunidade": oportunidade})


@router.post(PATH)
async def package_submit(request: Request, db: Session = Depends(get_db), settings=Depends(get_settings)):
    data = await form_data(request)
    payload, channel_slug = data.get("payload", ""), data.get("canal", "")
    if len(payload.encode("utf-8")) > MAX_IMPORT_BYTES:
        error = pk.PackageError(["JSON grande demais: o limite de importação é 2 MB. Nada foi gravado."])
        return _page(request, db, settings, data, status=413, error=error)
    oid, wps = _opportunity_id(data.get("oportunidade", "")), settings.words_per_second
    try:
        package = pk.parse_package(payload)
        if data.get("acao") == "gravar":  # qualquer outro valor só mostra a prévia
            pauta = pk.save_package(db, package, channel_slug, oid, wps)
            return redirect(f"/pautas/{pauta.id}", ok="Pacote gravado. Confira cada afirmação com o trecho da fonte "
                                                      "antes de aprovar o roteiro.")
        channel, opp = pk.check_package(db, package, channel_slug, oid)
    except pk.PackageError as e:
        return _page(request, db, settings, data, status=422, payload=payload, error=e)
    except SQLAlchemyError:
        log.exception("falha ao processar pacote JSON")  # o engine esconde os valores (hide_parameters)
        error = pk.PackageError(["O banco recusou a operação e nada foi gravado. Tente de novo; se continuar, "
                                 "veja logs/app.log."])
        db.rollback()
        return _page(request, db, settings, data, status=500, payload=payload, error=error)
    known = {h.text.strip().lower() for h in package.hooks}
    extra = list(dict.fromkeys(h.strip() for h in opp.hooks if h.strip() and h.strip().lower() not in known)) if opp else []
    scenes = [(s, estimate_seconds(s.narration, wps)) for s in package.script.scenes]
    return _page(request, db, settings, data, payload=payload, preview={
        "p": package, "channel": channel, "opp": opp, "sources": {s.id: s for s in package.sources}, "extra_hooks": extra,
        "scenes": scenes, "seconds": sum(sec for _, sec in scenes),
        "warnings": pk.package_warnings(package, wps, data.get("duracao", ""))})
