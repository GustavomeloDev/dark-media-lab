"""Login e logout (Etapa 3.3). A proteção das demais rotas fica em app/auth/middleware.py."""
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.auth.login import ThrottlePolicy, attempt_login
from app.auth.middleware import NOTICES, safe_next
from app.auth.sessions import COOKIE_NAME, SessionPolicy, revoke_session
from app.web.deps import form_data

router = APIRouter()


def _login_page(request: Request, next_url: str, username: str = "", error: str | None = None, status: int = 200,
                notice: str | None = None):
    return request.app.state.templates.TemplateResponse(
        request, "login.html", {"next": next_url, "username": username, "error": error, "notice": notice},
        status_code=status)


def _cookie_args(request: Request) -> dict:
    return {"path": "/", "httponly": True, "samesite": "strict", "secure": request.app.state.settings.cookie_secure}


@router.get("/login")
def login_form(request: Request, next: str = "/", aviso: str = ""):
    # Só códigos conhecidos viram texto (fixo); nada da URL é exibido.
    return _login_page(request, safe_next(next), notice=NOTICES.get(aviso))


@router.post("/login")
async def login_submit(request: Request):
    data = await form_data(request)
    # A senha vem do formulário original: form_data tira os espaços das pontas, e eles fazem parte da
    # senha (o terminal também a guarda exatamente como digitada). Já lido: isto não relê o corpo.
    username, password = data.get("username", ""), (await request.form()).get("password", "")
    next_url = safe_next(data.get("next", "/"))
    if not isinstance(username, str) or not isinstance(password, str):
        username, password = "", ""
    app = request.app

    def run():
        with app.state.db.SessionLocal() as db:
            return attempt_login(db, username, password, app.state.clock(),
                                 ThrottlePolicy.from_settings(app.state.settings),
                                 SessionPolicy.from_settings(app.state.settings))
    result = await run_in_threadpool(run)
    password = None  # noqa: F841 - não manter a senha além do necessário
    if not result.ok:
        return _login_page(request, next_url, username[:64], result.error, 429 if result.locked else 401)
    response = RedirectResponse(next_url, status_code=303)
    response.set_cookie(COOKIE_NAME, result.token, **_cookie_args(request))  # sem Max-Age: cookie de sessão
    return response


@router.post("/logout")
def logout(request: Request):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        with request.app.state.db.SessionLocal() as db:
            revoke_session(db, token, request.app.state.clock())
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(COOKIE_NAME, **_cookie_args(request))
    return response
