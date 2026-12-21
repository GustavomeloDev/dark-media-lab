"""Configuração central. Credenciais vêm apenas do ambiente/.env, nunca do banco."""
import logging
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
log = logging.getLogger(__name__)

# Login e sessão (Etapa 3.3): limites aceitos. Valor ausente, não inteiro ou fora do
# intervalo -> padrão seguro (com aviso no log, sem repetir o valor recebido).
AUTH_LIMITS: dict[str, tuple[int, int]] = {
    "session_idle_hours": (1, 168),
    "session_max_hours": (1, 168),
    "login_max_failures": (1, 20),
    "login_window_minutes": (1, 1440),
    "login_lock_minutes": (1, 1440),
}
_TRUE, _FALSE = {"1", "true", "yes", "on", "sim"}, {"0", "false", "no", "off", "nao", "não", ""}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_prefix="DML_", extra="ignore")

    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'dml.db'}"
    timezone: str = "America/Sao_Paulo"
    log_dir: Path = BASE_DIR / "logs"
    backup_dir: Path = BASE_DIR / "data" / "backups"  # backups do SQLite (fora do Git)
    host: str = "127.0.0.1"  # DML_HOST: só loopback (127.0.0.1, localhost, ::1); sem HTTPS
    port: int = 8000  # DML_PORT

    # Login e sessão (Etapa 3.3)
    session_idle_hours: int = 8  # DML_SESSION_IDLE_HOURS: expira após este tempo sem uso
    session_max_hours: int = 24  # DML_SESSION_MAX_HOURS: expira após este tempo desde o login
    login_max_failures: int = 5  # DML_LOGIN_MAX_FAILURES: falhas na janela que bloqueiam o nome
    login_window_minutes: int = 15  # DML_LOGIN_WINDOW_MINUTES
    login_lock_minutes: int = 15  # DML_LOGIN_LOCK_MINUTES
    cookie_secure: bool = False  # DML_COOKIE_SECURE: true só se servido por HTTPS

    @field_validator(*AUTH_LIMITS, mode="wrap")
    @classmethod
    def _bounded_int(cls, value, handler, info: ValidationInfo):
        default = cls.model_fields[info.field_name].default
        lo, hi = AUTH_LIMITS[info.field_name]
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            number = None
        if number is None or not lo <= number <= hi:
            log.warning("DML_%s inválida (use um inteiro de %s a %s); usando o padrão %s.",
                        info.field_name.upper(), lo, hi, default)
            return default
        return number

    @field_validator("cookie_secure", mode="wrap")
    @classmethod
    def _flag(cls, value, handler, info: ValidationInfo):
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in _TRUE or text in _FALSE:
            return text in _TRUE
        log.warning("DML_COOKIE_SECURE inválida (use true ou false); usando o padrão false.")
        return False

    # IA
    llm_provider: str = "none"  # "none" | "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "high"

    # Trend Radar
    trends_geo: str = "BR"
    news_lang: str = "pt-BR"
    http_timeout: float = 15.0
    request_delay: float = 1.5  # segundos entre chamadas às fontes públicas
    contact: str = ""  # opcional: e-mail/URL de contato no User-Agent (recomendado pela Wikimedia)

    @property
    def user_agent(self) -> str:
        base = "DarkMediaLab/0.1 (ferramenta local de pesquisa editorial"
        return f"{base}; {self.contact})" if self.contact else base + ")"

    # Narração estimada (palavras por segundo) — estimativa editorial, ajustável
    words_per_second: float = 2.5

    @property
    def llm_enabled(self) -> bool:
        return self.llm_provider.lower() == "anthropic"


@lru_cache
def get_settings() -> Settings:
    return Settings()
