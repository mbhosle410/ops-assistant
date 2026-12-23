from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ops:ops@localhost:5432/ops"

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str) -> str:
        """Accept the plain URL that Neon, Render or Heroku hand out.

        Hosts give "postgres://..." or "postgresql://...", which SQLAlchemy would
        open with psycopg2. This app ships psycopg 3, so name that driver.
        Query options such as ?sslmode=require pass through unchanged.
        """
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    embedding_provider: str = "hashing"  # "hashing" or "openai"
    embedding_dim: int = 384
    embedding_model: str = "text-embedding-3-small"

    llm_provider: str = "offline"  # "offline" or "openai"
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str | None = None
    openai_api_key: str | None = None

    logs_dir: Path = Path("./sample_logs")
    runbooks_dir: Path = Path("./runbooks")

    chunk_size: int = 800  # characters
    chunk_overlap: int = 100
    min_score: float = 0.1  # search results below this cosine similarity are dropped


@lru_cache
def get_settings() -> Settings:
    return Settings()
