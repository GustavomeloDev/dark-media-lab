from collections.abc import Iterator
from urllib.parse import urlencode

from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.csrf import FIELD as CSRF_FIELD
from app.security import form_part_limit


def get_db(request: Request) -> Iterator[Session]:
    yield from request.app.state.db.session()


def get_settings(request: Request):
    return request.app.state.settings


def render(request: Request, name: str, **ctx):
    return request.app.state.templates.TemplateResponse(request, name, ctx)


def redirect(url: str, ok: str | None = None, err: str | None = None) -> RedirectResponse:
    """Redireciona (303) com mensagens; a âncora (#...) fica sempre por último."""
    params = {k: v for k, v in (("ok", ok), ("err", err)) if v}
    base, _, fragment = url.partition("#")
    if params:
        base += ("&" if "?" in base else "?") + urlencode(params)
    return RedirectResponse(base + (f"#{fragment}" if fragment else ""), status_code=303)


def get_or_404(db: Session, model, obj_id: int):
    obj = db.get(model, obj_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Registro não encontrado")
    return obj


async def form_data(request: Request) -> dict:
    """Campos do formulário (sem o token CSRF). O formulário é lido uma única vez por
    requisição (o Starlette guarda o resultado); o limite por campo vem de `form_part_limit`."""
    form = await request.form(max_part_size=form_part_limit(request.scope.get("path", "")))
    return {k: (v.strip() if isinstance(v, str) else v) for k, v in form.items() if k != CSRF_FIELD}
