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

from markupsafe import Markup, escape

FIELD = "csrf_token"
_CONTEXT = b"dml-csrf-v1"


def token_for(session_token: str) -> str:
    """Token CSRF da sessão (43 caracteres base64url)."""
    digest = hmac.new(session_token.encode("ascii"), _CONTEXT, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def current_user(request):
    """Usuário validado pelo middleware de login (ou None)."""
    return request.scope.get("state", {}).get("user")


def csrf_input(request) -> Markup:
    """Campo oculto para os formulários POST. `autocomplete="off"` impede o navegador de
    restaurar um token antigo ao voltar no histórico."""
    user = current_user(request)
    if user is None:
        return Markup("")
    return Markup(f'<input type="hidden" name="{FIELD}" value="{escape(user.csrf_token)}" autocomplete="off">')
