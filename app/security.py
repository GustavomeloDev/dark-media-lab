"""Blindagem da aplicação local (Etapa 3.1).

O DARK MEDIA LAB funciona sem HTTPS: só pode escutar no próprio computador e só aceita
requisições que comprovadamente vêm das suas próprias páginas. O login (Etapa 3.3) fica em
app/auth/middleware.py e é instalado por `install(app, auth=...)`.

- `ensure_loopback_bind`: recusa iniciar escutando fora do loopback.
- `SecurityHeadersMiddleware`: cabeçalhos de segurança em todas as respostas.
- `HostCheckMiddleware`: só aceita Host 127.0.0.1, localhost ou [::1] (bloqueia DNS rebinding).
- `OriginCheckMiddleware`: POST/PUT/PATCH/DELETE só com Origin (ou Referer) da própria
  aplicação (bloqueia formulários enviados por outros sites — CSRF).
- `BodyLimitMiddleware`: limita o corpo das importações sem ler além do limite.
"""
import logging
import re
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, Response

log = logging.getLogger(__name__)

LOOPBACK_BIND = {"127.0.0.1", "localhost", "::1"}
ALLOWED_HOSTS = {"127.0.0.1", "localhost", "::1"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
DEFAULT_PORTS = {"http": 80, "https": 443}

MAX_IMPORT_BYTES = 2 * 1024 * 1024  # 2 MB (2 × 1024 × 1024 bytes) por arquivo/JSON importado
IMPORT_PATHS = re.compile(r"^/pautas/(import|pacote)$|^/pautas/\d+/(hooks|scripts)/import$")
FORM_OVERHEAD = 64 * 1024  # campos extras e delimitadores do formulário
# Campo de formulário urlencoded: cada byte do JSON pode virar %XX (3 bytes). O padrão do
# Starlette (1 MB por campo) recusaria JSON válido abaixo de 2 MB; o limite exato é checado na rota.
IMPORT_FORM_FIELD_BYTES = 3 * MAX_IMPORT_BYTES

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self'; "
       "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
       "frame-ancestors 'none'")
SECURITY_HEADERS = [
    (b"x-frame-options", b"DENY"),
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"same-origin"),
]


def form_part_limit(path: str) -> int:
    """Limite por campo de formulário para este caminho. Usado tanto pela rota (form_data) quanto
    pela checagem CSRF, que lê o formulário primeiro: os dois PRECISAM usar o mesmo limite, ou a
    importação de JSON entre 1 e 2 MB quebraria."""
    return IMPORT_FORM_FIELD_BYTES if IMPORT_PATHS.match(path or "") else 1024 * 1024  # padrão do Starlette


class UnsafeBindError(RuntimeError):
    """Tentativa de escutar fora do loopback."""


def ensure_loopback_bind(host: str) -> None:
    h = (host or "").strip().lower()
    if h not in LOOPBACK_BIND:
        raise UnsafeBindError(
            f"DML_HOST={host!r} não é permitido. O DARK MEDIA LAB funciona sem HTTPS e só pode escutar "
            "no próprio computador: use 127.0.0.1, localhost ou ::1.")


def split_host(value: str) -> tuple[str, int | None] | None:
    """'127.0.0.1:8000' / 'localhost' / '[::1]:8000' -> (host, porta). None se malformado."""
    value = (value or "").strip().lower()
    if not value:
        return None
    try:
        parts = urlsplit("//" + value)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if not host or parts.path or parts.query or parts.username or parts.password:
        return None
    return host, port


def _origin_of(url: str) -> tuple[str, str, int] | None:
    if not url or url == "null":
        return None
    try:
        parts = urlsplit(url)
        scheme, host, port = parts.scheme.lower(), parts.hostname, parts.port
    except ValueError:
        return None
    if scheme not in DEFAULT_PORTS or not host:
        return None
    return scheme, host, port or DEFAULT_PORTS[scheme]


def _header(scope, name: bytes) -> str | None:
    for k, v in scope.get("headers", []):
        if k == name:
            return v.decode("latin-1")
    return None


def _error_page(scope, code: int, detail: str) -> Response:
    """Página de erro da aplicação (sem detalhes internos); texto simples se indisponível."""
    templates = getattr(getattr(scope.get("app"), "state", None), "templates", None)
    if templates is not None:
        try:
            return templates.TemplateResponse(Request(scope), "error.html", {"code": code, "detail": detail},
                                              status_code=code)
        except Exception:  # noqa: BLE001 - a resposta de erro nunca pode falhar
            log.exception("falha ao renderizar página de erro")
    return HTMLResponse(f"<h1>Erro {code}</h1><p>{detail}</p>", status_code=code)


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message.get("headers", [])}
                message.setdefault("headers", [])
                message["headers"] = list(message["headers"]) + [h for h in SECURITY_HEADERS if h[0] not in present]
            await send(message)
        await self.app(scope, receive, send_with_headers)


class HostCheckMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            parsed = split_host(_header(scope, b"host"))
            if parsed is None or parsed[0] not in ALLOWED_HOSTS:
                log.warning("requisição recusada: host não permitido")
                return await PlainTextResponse("Requisição recusada: host não permitido.",
                                               status_code=400)(scope, receive, send)
        await self.app(scope, receive, send)


class OriginCheckMiddleware:
    """Exige que requisições que alteram estado venham da própria aplicação.

    Compara esquema, host e porta do Origin (ou, na falta dele, do Referer) com os da
    requisição (Host já validado). Sem nenhum dos dois, ou com Origin "null": recusa."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in UNSAFE_METHODS:
            return await self.app(scope, receive, send)
        host, port = split_host(_header(scope, b"host")) or ("", None)
        scheme = scope.get("scheme", "http")
        own = (scheme, host, port or DEFAULT_PORTS.get(scheme, 0))
        origin = _header(scope, b"origin")
        source = origin if origin is not None else _header(scope, b"referer")
        if source is None or _origin_of(source) != own:
            kind = "Origin" if origin is not None else "Referer" if source is not None else "nenhuma origem"
            log.warning("requisição %s %s recusada: origem não confirmada (%s)", scope["method"], scope["path"], kind)
            return await _error_page(
                scope, 403, "Requisição recusada: não foi possível confirmar que ela veio desta aplicação. "
                            "Nada foi alterado. Abra a página pelo endereço local e tente de novo.",
            )(scope, receive, send)
        await self.app(scope, receive, send)


class BodyLimitMiddleware:
    """Limita o corpo das rotas de importação sem ler além do limite.

    O conteúdo importado tem limite exato de 2 MB (verificado nas rotas). Aqui o limite é do
    corpo HTTP: multipart = 2 MB + margem; formulário urlencoded = 3 × 2 MB + margem, porque
    cada byte do JSON pode virar %XX (3 bytes) na codificação do formulário."""

    def __init__(self, app):
        self.app = app

    @staticmethod
    def body_cap(content_type: str) -> int:
        if content_type.startswith("multipart/form-data"):
            return MAX_IMPORT_BYTES + FORM_OVERHEAD
        return IMPORT_FORM_FIELD_BYTES + FORM_OVERHEAD

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in UNSAFE_METHODS or not IMPORT_PATHS.match(scope["path"]):
            return await self.app(scope, receive, send)
        cap = self.body_cap((_header(scope, b"content-type") or "").lower())

        def too_big():
            return _error_page(scope, 413, "Arquivo grande demais: o limite de importação é 2 MB. Nada foi importado.")
        declared = _header(scope, b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > cap:
            return await too_big()(scope, receive, send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                break
            size += len(message.get("body", b""))
            if size > cap:
                return await too_big()(scope, receive, send)
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                break
        replayed = False

        async def replay():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()
        await self.app(scope, replay, send)


def install(app, auth=None) -> None:
    """Ordem (de fora para dentro): cabeçalhos -> host -> origem -> [login] -> limite de corpo -> app.

    O login (Etapa 3.3) fica depois da origem e antes do limite de corpo: requisição sem
    sessão é redirecionada sem que o corpo seja lido."""
    app.add_middleware(BodyLimitMiddleware)
    if auth is not None:
        app.add_middleware(auth)
    app.add_middleware(OriginCheckMiddleware)
    app.add_middleware(HostCheckMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
