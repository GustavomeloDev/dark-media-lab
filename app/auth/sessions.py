"""Sessões de login (Etapa 3.3).

O token (256 bits, `secrets.token_urlsafe(32)`) só existe no cookie do navegador; o banco
guarda apenas o SHA-256 dele. Uma sessão vale enquanto

    agora < min(último uso + ociosidade, criação + máximo)

e o usuário estiver ativo e a sessão não tiver sido revogada. O último uso é gravado no
máximo a cada 60 s, para não escrever no banco a cada requisição.

Nada aqui registra, imprime ou devolve em mensagens o token ou o hash dele.
"""
import hashlib
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.auth.csrf import token_for as csrf_token_for
from app.models import User, UserSession

COOKIE_NAME = "dml_session"
TOKEN_BYTES = 32
TOUCH_INTERVAL = timedelta(seconds=60)
_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")  # formato exato de token_urlsafe(32)


@dataclass(frozen=True)
class SessionPolicy:
    idle: timedelta
    maximum: timedelta

    @classmethod
    def from_settings(cls, settings) -> "SessionPolicy":
        return cls(idle=timedelta(hours=settings.session_idle_hours),
                   maximum=timedelta(hours=settings.session_max_hours))

    def expires_at(self, s: UserSession) -> datetime:
        return min(s.last_seen_at + self.idle, s.created_at + self.maximum)


@dataclass(frozen=True)
class CurrentUser:
    """O que as rotas e os templates enxergam do usuário logado (sem hash nem token da sessão).
    `csrf_token` (Etapa 3.4) é derivado do token da sessão e fica fora do repr."""
    id: int
    username: str
    session_id: int
    csrf_token: str = field(default="", repr=False)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _well_formed(token) -> bool:
    return isinstance(token, str) and _TOKEN_RE.fullmatch(token) is not None


def create_session(db: Session, user: User, now: datetime, policy: SessionPolicy) -> str:
    """Cria a sessão, atualiza `last_login_at` e devolve o token puro (só para o cookie)."""
    token = secrets.token_urlsafe(TOKEN_BYTES)
    db.add(UserSession(user_id=user.id, token_hash=hash_token(token), created_at=now, last_seen_at=now))
    user.last_login_at = now
    # Limpeza oportunista: sessões criadas antes de agora - máximo já expiraram de qualquer forma.
    db.execute(delete(UserSession).where(UserSession.created_at < now - policy.maximum))
    db.commit()
    return token


def resolve_session(db: Session, token, now: datetime, policy: SessionPolicy) -> CurrentUser | None:
    """Usuário da sessão, ou None se o token for inválido, expirado, revogado ou de usuário inativo."""
    if not _well_formed(token):
        return None
    row = db.execute(select(UserSession, User).join(User, User.id == UserSession.user_id)
                     .where(UserSession.token_hash == hash_token(token))).first()
    if row is None:
        return None
    s, user = row
    if s.revoked_at is not None or not user.is_active or not now < policy.expires_at(s):
        return None
    if now - s.last_seen_at >= TOUCH_INTERVAL:
        s.last_seen_at = now
        db.commit()
    return CurrentUser(id=user.id, username=user.username, session_id=s.id, csrf_token=csrf_token_for(token))


def revoke_session(db: Session, token, now: datetime) -> bool:
    """Revoga no servidor a sessão deste token. True se havia uma sessão ativa."""
    if not _well_formed(token):
        return False
    result = db.execute(update(UserSession)
                        .where(UserSession.token_hash == hash_token(token), UserSession.revoked_at.is_(None))
                        .values(revoked_at=now))
    db.commit()
    return result.rowcount > 0


def revoke_all_except(db: Session, now: datetime, keep_token=None) -> int:
    """Revoga todas as sessões ativas, menos a do token informado. Usado após restaurar um
    backup: sessões que já tinham sido encerradas não podem voltar a valer."""
    q = update(UserSession).where(UserSession.revoked_at.is_(None))
    if _well_formed(keep_token):
        q = q.where(UserSession.token_hash != hash_token(keep_token))
    n = db.execute(q.values(revoked_at=now)).rowcount
    db.commit()
    return n
