from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (or a .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ops:ops@localhost:5432/ops"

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
