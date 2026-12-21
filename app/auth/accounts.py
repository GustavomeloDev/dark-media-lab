"""Criação da conta de administrador (única nesta versão)."""
import logging

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.passwords import AccountError, hash_password, normalize_username, validate_password
from app.models import User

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
