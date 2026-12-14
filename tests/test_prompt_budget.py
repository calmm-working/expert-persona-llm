"""Offline unit tests for T15 cost/latency optimization (prompt stability & context budget)."""

from __future__ import annotations

from persona_llm.generation.prompt_builder import (
    build_system_prompt,
    build_user_prompt,
    estimate_tokens,
)
from persona_llm.knowledge.base import RetrievedChunk
from persona_llm.knowledge.memory_store import InMemoryStore
from persona_llm.llm.base import Usage
from persona_llm.llm.fake import FakeLLM
from persona_llm.persona.schema import PersonaConfig, VoiceConfig
from persona_llm.pipeline import ExpertChat


def _demo_persona() -> PersonaConfig:
    return PersonaConfig(
        expert_id="demo_opt",
        display_name="Demo Expert",
        domain_description="Optimization domain.",
        voice=VoiceConfig(tone=["direct"]),
        reasoning_framework=["Measure before optimizing."],
        refusal_message="Outside scope.",
    )


def test_system_prompt_is_deterministic_for_implicit_caching():
    persona = _demo_persona()
    p1 = build_system_prompt(persona, mode="full")
    p2 = build_system_prompt(persona, mode="full")
    assert p1 == p2

    chat = ExpertChat(
        persona=persona,
        store=InMemoryStore(),
        llm=FakeLLM([]),
        persona_mode="full",
    )
    assert chat._system_prompt == p1


def test_user_prompt_enforces_token_budget_and_deduplicates_chunks(make_chunk):
    c1 = make_chunk("d1::0000", text="Alpha sentence. " * 20)
    c2 = make_chunk("d1::0001", text="Beta sentence. " * 20)
    retrieved = [
        RetrievedChunk(chunk=c1, score=0.9),
        RetrievedChunk(chunk=c1, score=0.85),  # duplicate chunk_id
        RetrievedChunk(chunk=c2, score=0.8),
    ]

    # Token budget of 120 tokens (~480 chars) fits c1 once, excludes duplicate and c2.
    prompt = build_user_prompt(
        "What is alpha?",
        retrieved,
        max_context_chars=9000,
        max_context_tokens=120,
    )
    assert prompt.count("d1::0000") == 1
    assert "d1::0001" not in prompt
    assert estimate_tokens(prompt) <= 150


def test_usage_tracks_cached_tokens_default_zero():
    u = Usage(input_tokens=500, output_tokens=100, cached_tokens=300, latency_ms=42.0, model="m")
    assert u.cached_tokens == 300
    assert Usage().cached_tokens == 0
