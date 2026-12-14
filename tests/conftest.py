"""Shared fixtures.

Contract tests import `persona_llm` modules INSIDE test functions (not at module level),
so that a missing module only fails the tests of its own task instead of aborting the
whole pytest collection. Keep this pattern until all modules exist (after T09).
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def root() -> Path:
    return ROOT


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def persona_path() -> Path:
    return FIXTURES / "persona_valid.yaml"


@pytest.fixture
def make_chunk():
    """Factory for Chunk objects with sensible defaults."""

    def _make(chunk_id: str = "doc_a::0000", text: str = "some text", **kw):
        from persona_llm.ingestion.models import Chunk

        base = {
            "chunk_id": chunk_id,
            "doc_id": chunk_id.split("::")[0],
            "expert_id": "test_expert",
            "text": text,
            "section": None,
            "title": "A title",
            "source_url": "https://example.com/a",
            "year": 2020,
        }
        base.update(kw)
        return Chunk(**base)

    return _make
