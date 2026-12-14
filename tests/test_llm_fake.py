"""Unit tests for offline FakeLLM, FakeEmbedder, and LLM protocols (task T05)."""

import math

import pytest
from pydantic import BaseModel

from persona_llm.llm.base import Embedder, LLMClient, Usage
from persona_llm.llm.fake import FakeEmbedder, FakeLLM


class _SampleSchema(BaseModel):
    answer: str


def test_fake_llm_satisfies_protocol_and_cycles_responses() -> None:
    """FakeLLM returns responses in order, repeats the last one, and records call state."""
    llm = FakeLLM(responses=["first", "second"])
    assert isinstance(llm, LLMClient)

    r1, u1 = llm.generate("sys-1", "prompt-1")
    r2, u2 = llm.generate("sys-2", "prompt-2", response_schema=_SampleSchema)
    r3, u3 = llm.generate("sys-3", "prompt-3")

    assert [r1, r2, r3] == ["first", "second", "second"]
    assert llm.calls == 3
    assert llm.last_system == "sys-3"
    assert llm.last_prompt == "prompt-3"
    for usage in (u1, u2, u3):
        assert isinstance(usage, Usage)
        assert usage.model == "fake"
        assert usage.latency_ms >= 0.0
        assert usage.input_tokens > 0


def test_fake_embedder_is_deterministic_normalized_and_semantic() -> None:
    """FakeEmbedder produces deterministic unit vectors with higher similarity for shared terms."""
    embedder = FakeEmbedder(dim=32)
    assert isinstance(embedder, Embedder)

    vecs_a = embedder.embed(["insurance float compounding", "insurance float growth", "kubernetes"])
    vecs_b = embedder.embed(["insurance float compounding", "insurance float growth", "kubernetes"])

    assert vecs_a == vecs_b
    assert all(len(v) == 32 for v in vecs_a)
    for v in vecs_a:
        norm = math.sqrt(sum(x * x for x in v))
        assert norm == pytest.approx(1.0, abs=1e-6)

    sim_related = sum(a * b for a, b in zip(vecs_a[0], vecs_a[1], strict=True))
    sim_unrelated = sum(a * b for a, b in zip(vecs_a[0], vecs_a[2], strict=True))
    assert sim_related > sim_unrelated


def test_fake_embedder_handles_empty_list() -> None:
    """FakeEmbedder returns an empty list for empty input."""
    assert FakeEmbedder().embed([]) == []
