"""Unit tests for query rewriting and automatic year extraction (task T13)."""

from __future__ import annotations

import json

from persona_llm.generation.query_rewrite import extract_year_fallback, rewrite_query
from persona_llm.knowledge.memory_store import InMemoryStore
from persona_llm.llm.base import Usage
from persona_llm.llm.fake import FakeLLM
from persona_llm.persona.loader import load_persona
from persona_llm.pipeline import ExpertChat


def test_extract_year_fallback():
    assert extract_year_fallback("What did Buffett say about derivatives in 2002?") == 2002
    assert extract_year_fallback("Compare 2008 and 2020 letters.") is None
    assert extract_year_fallback("What is insurance float?") is None


def test_rewrite_query_parses_json_and_falls_back_on_error(persona_path):
    persona = load_persona(persona_path)

    good_llm = FakeLLM(
        responses=[
            json.dumps(
                {
                    "search_query": "derivatives financial weapons mass destruction",
                    "year": 2002,
                    "topic": "derivatives",
                }
            )
        ]
    )
    rw, usage = rewrite_query("In 2002 what did you say about derivatives?", persona, good_llm)
    assert rw.search_query == "derivatives financial weapons mass destruction"
    assert rw.year == 2002
    assert rw.topic == "derivatives"
    assert usage.model == "fake"

    bad_llm = FakeLLM(responses=["not valid json"])
    rw_fallback, _ = rewrite_query("In 2008 how was the economy?", persona, bad_llm)
    assert rw_fallback.search_query == "In 2008 how was the economy?"
    assert rw_fallback.year == 2008


def test_pipeline_uses_rewritten_query_year_filter_and_accumulates_usage(persona_path, make_chunk):
    persona = load_persona(persona_path)
    store = InMemoryStore()
    store.add(
        [
            make_chunk(
                "doc_1995::0000",
                "Float is money we hold in insurance operations.",
                expert_id=persona.expert_id,
                year=1995,
            ),
            make_chunk(
                "doc_2008::0000",
                "Float grew steadily despite the 2008 financial panic.",
                expert_id=persona.expert_id,
                year=2008,
            ),
        ]
    )

    class MeteredFakeLLM(FakeLLM):
        def __init__(self, responses: list[str], in_tok: int, out_tok: int, lat_ms: float) -> None:
            super().__init__(responses)
            self._in_tok = in_tok
            self._out_tok = out_tok
            self._lat_ms = lat_ms

        def generate(self, system: str, prompt: str, response_schema=None):
            text, _ = super().generate(system, prompt, response_schema=response_schema)
            return text, Usage(
                input_tokens=self._in_tok,
                output_tokens=self._out_tok,
                latency_ms=self._lat_ms,
                model="metered-fake",
            )

    rewrite_llm = MeteredFakeLLM(
        responses=[json.dumps({"search_query": "float financial panic", "year": 2008})],
        in_tok=30,
        out_tok=12,
        lat_ms=15.0,
    )
    gen_llm = MeteredFakeLLM(
        responses=[
            json.dumps(
                {
                    "answer": "In 2008 float grew steadily despite the panic.",
                    "citations": [
                        {"chunk_id": "doc_2008::0000", "quote": "Float grew steadily despite"}
                    ],
                    "refused": False,
                    "refusal_reason": None,
                }
            )
        ],
        in_tok=200,
        out_tok=40,
        lat_ms=100.0,
    )

    chat = ExpertChat(
        persona=persona,
        store=store,
        llm=gen_llm,
        k=5,
        min_score=0.3,
        rewrite_llm=rewrite_llm,
        enable_query_rewrite=True,
        enable_year_filter=True,
    )
    answer, retrieved, _ = chat.ask_with_trace("How did float perform in 2008?")
    assert answer.refused is False
    assert [r.chunk.chunk_id for r in retrieved] == ["doc_2008::0000"]
    assert answer.usage.input_tokens == 230
    assert answer.usage.output_tokens == 52
    assert answer.usage.latency_ms == 115.0
