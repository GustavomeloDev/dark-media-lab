"""Token CSRF (Etapa 3.4).

O token é derivado do token da sessão, sem guardar nada e sem chave no servidor:

    csrf = base64url(HMAC-SHA256(chave = token puro da sessão, mensagem = "dml-csrf-v1"))

O token puro da sessão só existe no cookie HttpOnly (o banco guarda só o SHA-256 dele), então
sem o cookie não é possível calcular o CSRF; e o valor exposto no HTML não revela o token da
sessão. Muda a cada login e continua valendo após reiniciar o servidor.

A validação é central (`require_csrf`, dependência global da aplicação): toda rota com
POST/PUT/PATCH/DELETE exige o campo `csrf_token`, exceto a única isenção, POST /login, que
ainda não tem sessão e continua protegido pelas checagens de Host e Origin/Referer.

O valor do token nunca vai para logs, URLs ou mensagens de erro.
"""
import base64
import hashlib
import hmac
import logging

from fastapi import HTTPException, Request
from markupsafe import Markup, escape

from app.security import form_part_limit

log = logging.getLogger(__name__)

FIELD = "csrf_token"
_CONTEXT = b"dml-csrf-v1"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
# Isenção ÚNICA e exata: o login ainda não tem sessão (Host e Origin/Referer continuam valendo).
EXEMPT = frozenset({("POST", "/login")})
# Texto fixo. Não manda recarregar (o navegador reenviaria o mesmo token antigo).
REFUSED = ("Envio recusado: não foi possível confirmar que este formulário pertence à sua sessão atual "
           "(ele pode ter sido aberto antes de você sair e entrar de novo). Nada foi alterado. "
           "Volte à página anterior, confira os dados e envie de novo.")


def token_for(session_token: str) -> str:
    """Token CSRF da sessão (43 caracteres base64url)."""
    digest = hmac.new(session_token.encode("ascii"), _CONTEXT, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def current_user(request):
    """Usuário validado pelo middleware de login (ou None)."""
    return request.scope.get("state", {}).get("user")


async def require_csrf(request: Request) -> None:
    """Dependência GLOBAL da aplicação: roda antes de qualquer rota, inclusive as futuras.

    O formulário é lido aqui com o mesmo limite por campo que a rota usará (o Starlette guarda o
    resultado, então não há segunda leitura). O limite de 2 MB do corpo já foi aplicado antes,
    pelo middleware. Sem token válido: 403, e a rota não executa."""
    method, path = request.method, request.scope.get("path", "")
    if method in SAFE_METHODS or (method, path) in EXEMPT:
        return
    user = current_user(request)
    if user is None or not user.csrf_token:
        reason = "sem sessão"
    else:
        values = (await request.form(max_part_size=form_part_limit(path))).getlist(FIELD)
        if not values:
            reason = "ausente"
        elif len(values) != 1 or not isinstance(values[0], str) or not values[0].isascii():
            reason = "inválido"
        elif not hmac.compare_digest(values[0].encode("ascii"), user.csrf_token.encode("ascii")):
            reason = "inválido"
        else:
            return
    log.warning("%s %s recusado: token CSRF %s", method, path, reason)  # nunca o valor
    raise HTTPException(status_code=403, detail=REFUSED)


def csrf_input(request) -> Markup:
    """Campo oculto para os formulários POST. `autocomplete="off"` impede o navegador de
    restaurar um token antigo ao voltar no histórico."""
    user = current_user(request)
    if user is None:
        return Markup("")
    return Markup(f'<input type="hidden" name="{FIELD}" value="{escape(user.csrf_token)}" autocomplete="off">')
