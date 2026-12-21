"""Proteção central das rotas (Etapa 3.3).

Tudo exige login, exceto `/login` e `/static/...`. Por ser um middleware, rotas novas já
nascem protegidas, e rotas inexistentes também levam ao login (sem revelar o 404).

- Sem sessão válida: GET/HEAD -> 303 para /login?next=<caminho>; demais métodos -> 303 para
  /login, sem executar nada (a requisição nem chega à rota).
- Se havia um cookie de sessão (expirada ou revogada), o login mostra um aviso de texto fixo
  (Etapa 3.4): `?aviso=sessao` (GET) ou `?aviso=sessao-acao` (alteração não executada).
- Com sessão válida em /login -> 303 para /.
- Respostas que passam por aqui (tudo menos /static) recebem `Cache-Control: no-store`.

Ordem na pilha: cabeçalhos -> host -> origem (Etapa 3.1) -> autenticação -> limite de corpo.
"""
import logging
import string
from urllib.parse import quote, unquote, urlencode, urlsplit

from sqlalchemy.exc import OperationalError
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection
from starlette.responses import RedirectResponse

from app.auth.sessions import COOKIE_NAME, SessionPolicy, resolve_session
from app.security import _error_page

log = logging.getLogger(__name__)

LOGIN_PATH = "/login"
PUBLIC_PREFIX = "/static/"
NEXT_MAX = 2048
_CONTROL = set(map(chr, range(32))) | {"\x7f"}
_PATH_SAFE = string.ascii_letters + string.digits + "-._~!$&'()*+,;=:@/%"
# Avisos da tela de login: a URL leva só o código; o texto é sempre um destes, fixo.
NOTICES = {
    "sessao": "Sua sessão terminou. Entre de novo para continuar.",
    "sessao-acao": "Sua sessão terminou. Entre de novo; a última ação não foi executada.",
}


def safe_next(value) -> str:
    """Destino interno seguro para depois do login; qualquer outra coisa vira "/".

    Aceita só caminho iniciado por um único "/", sem "//", sem "\\", sem esquema/host e sem
    caracteres de controle — checado no valor recebido e em cada nível de decodificação."""
    if not isinstance(value, str) or not value or len(value) > NEXT_MAX:
        return "/"
    current = value
    for _ in range(4):  # valor recebido + até 3 decodificações (%252f -> %2f -> /)
        if (not current.startswith("/") or current.startswith("//") or "\\" in current
                or any(c in _CONTROL for c in current)):
            return "/"
        try:
            parts = urlsplit(current)
        except ValueError:
            return "/"
        if parts.scheme or parts.netloc:
            return "/"
        decoded = unquote(current)
        if decoded == current:
            return value
        current = decoded
    return "/"  # codificado demais: não vale a pena arriscar


def login_url(scope) -> str:
    path = quote(scope.get("path", "/"), safe=_PATH_SAFE)
    query = scope.get("query_string", b"").decode("latin-1")
    target = path + (f"?{query}" if query else "")
    return f"{LOGIN_PATH}?{urlencode({'next': target})}" if safe_next(target) == target and target != "/" else LOGIN_PATH


def with_notice(url: str, code: str) -> str:
    assert code in NOTICES
    return f"{url}{'&' if '?' in url else '?'}{urlencode({'aviso': code})}"


def _no_store(send):
    async def wrapped(message):
        if message["type"] == "http.response.start":
            headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"cache-control"]
            message["headers"] = headers + [(b"cache-control", b"no-store")]
        await send(message)
    return wrapped


def _redirect(url: str, clear_cookie: bool, settings) -> RedirectResponse:
    r = RedirectResponse(url, status_code=303)
    if clear_cookie:
        r.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=settings.cookie_secure)
    return r


class AuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or scope["path"].startswith(PUBLIC_PREFIX):
            return await self.app(scope, receive, send)
        app = scope["app"]
        token = HTTPConnection(scope).cookies.get(COOKIE_NAME)
        try:
            user = await run_in_threadpool(self._resolve, app, token) if token else None
        except OperationalError:
            # Ex.: backup antigo restaurado sem as tabelas de sessão. Não abre nada sem login.
            log.exception("não foi possível verificar a sessão")
            return await _error_page(scope, 503, "Não foi possível verificar o login: o banco parece "
                                                 "desatualizado. Pare o servidor e veja "
                                                 "`python -m app.dbtools status`; se houver migração pendente, "
                                                 "rode `python -m app.dbtools migrar`.")(scope, receive, _no_store(send))
        if scope["type"] == "websocket":  # nenhuma rota usa websocket; se surgir, já exige login
            if user is None:
                return await send({"type": "websocket.close", "code": 1008})
            return await self.app(scope, receive, send)

        send = _no_store(send)
        settings = app.state.settings
        if scope["path"] == LOGIN_PATH:
            if user is not None:
                return await _redirect("/", False, settings)(scope, receive, send)
            return await self.app(scope, receive, send)
        if user is None:
            reading = scope["method"] in ("GET", "HEAD")
            target = login_url(scope) if reading else LOGIN_PATH
            if token is not None:  # havia uma sessão, que terminou
                target = with_notice(target, "sessao" if reading else "sessao-acao")
            return await _redirect(target, token is not None, settings)(scope, receive, send)
        scope.setdefault("state", {})["user"] = user
        await self.app(scope, receive, send)

    @staticmethod
    def _resolve(app, token):
        with app.state.db.SessionLocal() as db:
            return resolve_session(db, token, app.state.clock(), SessionPolicy.from_settings(app.state.settings))
