"""Unit tests for application settings."""

from pathlib import Path

import pytest

from persona_llm.config import Settings, get_settings


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings exposes expected defaults when env vars are unset."""
    for var in (
        "GEMINI_API_KEY",
        "GEN_MODEL",
        "LIGHT_MODEL",
        "JUDGE_MODEL",
        "DECISION_MODEL",
        "EMBED_MODEL",
        "DATA_DIR",
        "EXPERTS_DIR",
        "INDEX_DIR",
        "EVAL_MAX_CONCURRENCY",
        "LOG_LEVEL",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)
    assert settings.gemini_api_key == ""
    assert settings.gen_model == "gemini-4-hydrogen"
    assert settings.light_model == "gemini-3.5-flash-lite"
    assert settings.judge_model == "gemini-4-neon"
    assert settings.decision_model == "gemini-decision-1"
    assert settings.embed_model == "gemini-embedding-2"
    assert settings.data_dir == Path("data")
    assert settings.experts_dir == Path("experts")
    assert settings.index_dir == Path("data/index")
    assert settings.eval_max_concurrency == 4
    assert settings.log_level == "INFO"


def test_settings_reads_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings loads values from a .env file and respects env overrides."""
    env_file = tmp_path / ".env"
    env_file.write_text(
        "GEMINI_API_KEY=test-key\n"
        "GEN_MODEL=custom-gen\n"
        "DATA_DIR=custom_data\n"
        "EVAL_MAX_CONCURRENCY=8\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEN_MODEL", raising=False)
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.delenv("EVAL_MAX_CONCURRENCY", raising=False)

    settings = Settings(_env_file=env_file)
    assert settings.gemini_api_key == "test-key"
    assert settings.gen_model == "custom-gen"
    assert settings.data_dir == Path("custom_data")
    assert settings.eval_max_concurrency == 8


def test_get_settings_returns_cached_instance() -> None:
    """get_settings caches the Settings instance."""
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()
    assert first is second
