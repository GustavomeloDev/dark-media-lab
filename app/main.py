"""Dark Media Lab — aplicação web local (FastAPI + Jinja2 + SQLite)."""
import logging
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import Settings, get_settings
from app.db import Database
from app.dbtools.migrations import prepare_database
from app.dbtools.sqlite_util import human_size
from app.domain import enums
from app.domain.scoring import CRITERIA
from app.auth.csrf import csrf_input, require_csrf
from app.auth.middleware import AuthMiddleware
from app.logging_setup import setup_logging
from app.models import utcnow
from app.security import ensure_loopback_bind, install as install_security
from app.seed import seed_channels
from app.web.routes import auth, calendar, channels, dashboard, database, hooks, package, pautas, radar, scripts, settings as settings_routes

WEB = Path(__file__).parent / "web"
log = logging.getLogger(__name__)


def _dt(value: datetime | None, fmt: str = "%d/%m/%Y %H:%M") -> str:
    return value.strftime(fmt) if value else "—"


def create_app(settings: Settings | None = None, http_client=None, clock=None) -> FastAPI:
    settings = settings or get_settings()
    ensure_loopback_bind(settings.host)  # antes de qualquer acesso a logs ou banco
    setup_logging(settings.log_dir)
    # require_csrf é global: vale para todas as rotas, inclusive as incluídas depois (Etapa 3.4).
    app = FastAPI(title="Dark Media Lab", docs_url=None, redoc_url=None, dependencies=[Depends(require_csrf)])
    app.state.settings = settings
    app.state.http_client = http_client  # injetável em testes
    app.state.clock = clock or utcnow  # relógio (UTC) de sessões e tentativas; injetável em testes
    # Cria banco novo ou marca banco da v0.1; migrações pendentes exigem comando manual
    # (python -m app.dbtools migrar) e impedem a inicialização com mensagem clara.
    prepare_database(settings.database_url, settings.backup_dir)
    app.state.db = Database(settings.database_url)
    with app.state.db.SessionLocal() as s:
        if n := seed_channels(s):
            log.info("canais iniciais criados: %s", n)

    templates = Jinja2Templates(directory=WEB / "templates")
    templates.env.filters["dt"] = _dt
    templates.env.filters["filesize"] = human_size
    templates.env.globals.update(E=enums, CRITERIA=CRITERIA, settings=settings, csrf_input=csrf_input)
    app.state.templates = templates
    app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
    # Ordem (de fora para dentro): cabeçalhos -> host -> origem -> login -> limite de corpo -> rotas.
    install_security(app, auth=AuthMiddleware)

    # package antes de pautas: /pautas/pacote não pode cair em /pautas/{pid}.
    for r in (auth, dashboard, radar, package, pautas, hooks, scripts, calendar, channels, settings_routes, database):
        app.include_router(r.router)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return templates.TemplateResponse(request, "error.html", {"code": exc.status_code, "detail": exc.detail},
                                          status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("erro não tratado em %s", request.url.path)
        return HTMLResponse(templates.get_template("error.html").render(
            request=request, code=500, detail="Erro interno. Detalhes em logs/app.log."), status_code=500)

    return app
