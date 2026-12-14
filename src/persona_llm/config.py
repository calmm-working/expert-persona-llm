"""Application settings loaded from environment variables and `.env`."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for Expert Persona LLM."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""

    # Models
    gen_model: str = "gemini-4-hydrogen"
    light_model: str = "gemini-3.5-flash-lite"
    judge_model: str = "gemini-4-neon"
    decision_model: str = "gemini-decision-1"
    embed_model: str = "gemini-embedding-2"

    # Paths
    data_dir: Path = Path("data")
    experts_dir: Path = Path("experts")
    index_dir: Path = Path("data/index")

    # Eval & logging
    eval_max_concurrency: int = 4
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
