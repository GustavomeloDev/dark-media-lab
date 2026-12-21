"""Configuração central. Credenciais vêm apenas do ambiente/.env, nunca do banco."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_prefix="DML_", extra="ignore")

    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'dml.db'}"
    timezone: str = "America/Sao_Paulo"
    log_dir: Path = BASE_DIR / "logs"
    backup_dir: Path = BASE_DIR / "data" / "backups"  # backups do SQLite (fora do Git)
    host: str = "127.0.0.1"  # DML_HOST: só loopback (127.0.0.1, localhost, ::1); a aplicação não tem login
    port: int = 8000  # DML_PORT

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
