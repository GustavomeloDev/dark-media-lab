"""Login com limite de tentativas (Etapa 3.3).

Regras:
- Chave do limite: o nome digitado, normalizado (sem espaços nas pontas, minúsculas) e
  truncado em 64 caracteres. Vale igual para nomes que existem e que não existem.
- `login_max_failures` falhas com menos de `login_window_minutes` entre a primeira e a última
  bloqueiam o nome por `login_lock_minutes`, contados da falha que atingiu o limite.
- Durante o bloqueio a senha NÃO é verificada e a tentativa NÃO é registrada, então não
  estende o prazo.
- Um login bem-sucedido zera a contagem (falhas anteriores a ele não contam).
- Usuário inexistente, senha errada e usuário inativo: mesma resposta e o mesmo custo
  (exatamente um scrypt, via `verify_password_or_dummy`).
- Registros mais antigos que janela + bloqueio são apagados a cada tentativa registrada.

As tentativas são serializadas por um lock do processo: duas requisições simultâneas não
conseguem passar juntas pela checagem do limite.

A senha pode ser trocada por OUTRO processo (`python -m app.auth redefinir-senha`) enquanto o
scrypt roda. Por isso, com a trava de escrita do banco já obtida, o hash e a situação da conta
são relidos: se mudaram, o login é recusado e nenhuma sessão é criada (Etapa 3.5).
"""
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth.passwords import AccountError, normalize_username, verify_password_or_dummy
from app.auth.sessions import SessionPolicy, create_session
from app.models import LoginAttempt, User

log = logging.getLogger(__name__)

KEY_MAX = 64
FAILED = "Usuário ou senha incorretos."
LOCKED = "Muitas tentativas. Tente novamente em alguns minutos."
_serial = threading.Lock()


@dataclass(frozen=True)
class ThrottlePolicy:
    max_failures: int
    window: timedelta
    lock: timedelta

    @classmethod
    def from_settings(cls, settings) -> "ThrottlePolicy":
        return cls(max_failures=settings.login_max_failures,
                   window=timedelta(minutes=settings.login_window_minutes),
                   lock=timedelta(minutes=settings.login_lock_minutes))


@dataclass(frozen=True)
class LoginResult:
    ok: bool
    token: str | None = None  # só no sucesso; vai direto para o cookie
    error: str | None = None
    locked: bool = False


def attempt_key(raw) -> str:
    return (raw if isinstance(raw, str) else "").strip().lower()[:KEY_MAX]


def locked_until(db: Session, key: str, now: datetime, policy: ThrottlePolicy) -> datetime | None:
    """Fim do bloqueio do nome, ou None se não estiver bloqueado agora."""
    since = now - policy.window - policy.lock  # falhas mais antigas não influem mais
    last_ok = db.scalar(select(func.max(LoginAttempt.attempted_at)).where(
        LoginAttempt.username == key, LoginAttempt.succeeded.is_(True), LoginAttempt.attempted_at > since))
    q = select(LoginAttempt.attempted_at).where(
        LoginAttempt.username == key, LoginAttempt.succeeded.is_(False), LoginAttempt.attempted_at > since)
    if last_ok is not None:
        q = q.where(LoginAttempt.attempted_at > last_ok)
    times = sorted(db.scalars(q))
    n = policy.max_failures
    until = None
    for i in range(n - 1, len(times)):
        if times[i] - times[i - n + 1] < policy.window:  # n falhas dentro da janela, terminando em times[i]
            until = times[i] + policy.lock
    return until if until is not None and now < until else None


def _cleanup(db: Session, now: datetime, policy: ThrottlePolicy) -> None:
    """Apaga tentativas antigas. É a primeira escrita da transação: mesmo sem nada a apagar,
    obtém a trava de escrita do SQLite, mantida até o commit."""
    db.execute(delete(LoginAttempt).where(LoginAttempt.attempted_at < now - policy.window - policy.lock))


def _unchanged(db: Session, user: User) -> bool:
    """A conta ainda está ativa e com o hash que acabou de ser verificado? Chamar só com a trava de
    escrita. Lê as COLUNAS: `select(User)` devolveria o objeto antigo guardado na sessão."""
    row = db.execute(select(User.password_hash, User.is_active).where(User.id == user.id)).first()
    return row is not None and row.is_active and row.password_hash == user.password_hash


def attempt_login(db: Session, username, password, now: datetime, throttle: ThrottlePolicy,
                  sessions: SessionPolicy) -> LoginResult:
    key = attempt_key(username)
    with _serial:
        if locked_until(db, key, now, throttle) is not None:
            log.warning("login recusado: nome temporariamente bloqueado por excesso de tentativas")
            return LoginResult(ok=False, error=LOCKED, locked=True)
        try:
            user = db.scalar(select(User).where(User.username == normalize_username(username)))
        except AccountError:
            user = None  # nome em formato inválido: tratado como inexistente
        ok = verify_password_or_dummy(password, user.password_hash if user is not None else None)
        _cleanup(db, now, throttle)  # obtém a trava de escrita; só depois dela a releitura vale
        ok = ok and _unchanged(db, user)
        db.add(LoginAttempt(username=key, attempted_at=now, succeeded=ok))
        if not ok:
            db.commit()
            if locked_until(db, key, now, throttle) is not None:
                log.warning("login recusado; limite de tentativas atingido, nome bloqueado temporariamente")
            else:
                log.warning("login recusado: usuário ou senha incorretos")
            return LoginResult(ok=False, error=FAILED)
        token = create_session(db, user, now, sessions)  # também grava a tentativa (commit)
        log.info("login: %s", user.username)
        return LoginResult(ok=True, token=token)
