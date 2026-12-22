"""Criação da conta de administrador (única nesta versão) e redefinição da senha dela.

Nada aqui registra, imprime ou inclui em mensagens a senha ou o hash.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.login import attempt_key
from app.auth.passwords import AccountError, hash_password, normalize_username, validate_password
from app.models import LoginAttempt, User, UserSession

log = logging.getLogger(__name__)


def create_user(db: Session, username: str, password: str) -> User:
    """Valida e cria o administrador. Recusa nome repetido e qualquer segundo usuário."""
    name = normalize_username(username)
    validate_password(password, name)
    if db.scalar(select(User.id).where(User.username == name)) is not None:
        raise AccountError(f"O usuário '{name}' já existe.")
    if db.scalar(select(func.count()).select_from(User)):
        raise AccountError("Já existe um administrador. Esta versão permite apenas um usuário.")
    user = User(username=name, password_hash=hash_password(password), is_active=True)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AccountError(f"O usuário '{name}' já existe.") from None
    log.info("conta de administrador criada: %s", name)
    return user


@dataclass(frozen=True)
class Account:
    """A conta como estava quando a redefinição começou; o hash fica fora do repr."""
    id: int
    username: str
    password_hash: str = field(repr=False)


def only_account(db: Session) -> Account:
    """O administrador único e ativo, ou AccountError com a orientação."""
    found = db.execute(select(User.id, User.username, User.password_hash, User.is_active).limit(2)).all()
    if not found:
        raise AccountError("Não há administrador neste banco. Crie a conta com: python -m app.auth criar-usuario.")
    if len(found) > 1:
        raise AccountError("Há mais de um usuário neste banco, situação não prevista nesta versão.")
    user = found[0]
    if not user.is_active:
        raise AccountError(f"A conta '{user.username}' está inativa, e este comando não reativa contas.")
    return Account(user.id, user.username, user.password_hash)


def reset_password(db: Session, account: Account, new_hash: str, now: datetime) -> None:
    """Troca o hash, encerra todas as sessões e limpa o bloqueio de login da conta, com um único
    commit: ou tudo é gravado, ou nada (Etapa 3.5).

    `new_hash` vem pronto para a trava do banco durar pouco. A primeira instrução já é uma escrita:
    obtém a trava do SQLite e só vale se a conta ainda for a lida no início (ativa, mesmo hash)."""
    try:
        changed = db.execute(update(User).where(
            User.id == account.id, User.username == account.username, User.is_active.is_(True),
            User.password_hash == account.password_hash).values(password_hash=new_hash, updated_at=now)).rowcount
        if changed != 1:
            raise AccountError("A conta mudou enquanto a senha era digitada (outra redefinição ou a restauração "
                               "de um backup). Rode o comando de novo.")
        db.execute(update(UserSession).where(UserSession.revoked_at.is_(None)).values(revoked_at=now))
        db.execute(delete(LoginAttempt).where(LoginAttempt.username == attempt_key(account.username)))
        db.commit()
    except BaseException:  # inclui Ctrl+C no meio da gravação
        db.rollback()
        raise
    log.info("senha redefinida: %s", account.username)


def has_hash(db: Session, account: Account, password_hash: str) -> bool:
    """A conta está com este hash? Usado para informar o que ficou gravado depois de uma falha."""
    return db.scalar(select(User.password_hash).where(User.id == account.id)) == password_hash
