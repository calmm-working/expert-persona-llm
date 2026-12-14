"""Contract tests for pipeline.ExpertChat (task T08). Uses FakeLLM + InMemoryStore only.

The LLM is expected to return JSON matching ExpertAnswer WITHOUT the `usage` field:
{"answer": str, "citations": [{"chunk_id": str, "quote": str}], "refused": bool,
 "refusal_reason": str | null}
"""

import json


def _api():
    from persona_llm.knowledge.memory_store import InMemoryStore
    from persona_llm.llm.fake import FakeLLM
    from persona_llm.persona.loader import load_persona
    from persona_llm.pipeline import ExpertChat

    return ExpertChat, InMemoryStore, FakeLLM, load_persona


def _llm_json(answer: str, citations: list[dict]) -> str:
    return json.dumps(
        {"answer": answer, "citations": citations, "refused": False, "refusal_reason": None}
    )


def _store_with_data(InMemoryStore, make_chunk):
    store = InMemoryStore()
    store.add(
        [
            make_chunk("doc_a::0000", "Compound interest rewards patience over many decades."),
            make_chunk("doc_b::0000", "Tomatoes need sun and patient watering."),
        ]
    )
    return store


def test_refuses_without_calling_llm_when_store_is_empty(persona_path):
    ExpertChat, InMemoryStore, FakeLLM, load_persona = _api()
    llm = FakeLLM(responses=[_llm_json("should not be used", [])])
    chat = ExpertChat(load_persona(persona_path), InMemoryStore(), llm, k=3, min_score=0.3)
    result = chat.ask("How do rockets reach orbit?")
    assert result.refused is True
    assert llm.calls == 0
    assert "never written" in (result.answer + (result.refusal_reason or ""))


def test_answers_with_valid_citations(persona_path, make_chunk):
    ExpertChat, InMemoryStore, FakeLLM, load_persona = _api()
    llm = FakeLLM(
        responses=[
            _llm_json(
                "Patience is what makes compounding work.",
                [{"chunk_id": "doc_a::0000", "quote": "Compound interest rewards patience"}],
            )
        ]
    )
    store = _store_with_data(InMemoryStore, make_chunk)
    chat = ExpertChat(load_persona(persona_path), store, llm, k=3, min_score=0.3)
    result = chat.ask("Why does compound interest reward patience?")
    assert result.refused is False
    assert llm.calls == 1
    assert [c.chunk_id for c in result.citations] == ["doc_a::0000"]


def test_invalid_citations_are_dropped(persona_path, make_chunk):
    ExpertChat, InMemoryStore, FakeLLM, load_persona = _api()
    llm = FakeLLM(
        responses=[
            _llm_json(
                "Answer.",
                [
                    {"chunk_id": "doc_a::0000", "quote": "Compound interest rewards patience"},
                    {"chunk_id": "doc_a::0000", "quote": "a sentence that does not exist"},
                    {"chunk_id": "ghost::0001", "quote": "patience"},
                ],
            )
        ]
    )
    store = _store_with_data(InMemoryStore, make_chunk)
    chat = ExpertChat(load_persona(persona_path), store, llm, k=3, min_score=0.3)
    result = chat.ask("Why does compound interest reward patience?")
    assert [(c.chunk_id, c.quote) for c in result.citations] == [
        ("doc_a::0000", "Compound interest rewards patience")
    ]


def test_prompt_contains_persona_and_retrieved_context(persona_path, make_chunk):
    ExpertChat, InMemoryStore, FakeLLM, load_persona = _api()
    llm = FakeLLM(responses=[_llm_json("ok", [])])
    store = _store_with_data(InMemoryStore, make_chunk)
    chat = ExpertChat(load_persona(persona_path), store, llm, k=3, min_score=0.3)
    chat.ask("Why does compound interest reward patience?")
    full_prompt = llm.last_system + "\n" + llm.last_prompt
    assert "Test Expert" in full_prompt
    assert "doc_a::0000" in full_prompt


def test_usage_is_reported(persona_path, make_chunk):
    ExpertChat, InMemoryStore, FakeLLM, load_persona = _api()
    llm = FakeLLM(responses=[_llm_json("ok", [])])
    store = _store_with_data(InMemoryStore, make_chunk)
    chat = ExpertChat(load_persona(persona_path), store, llm, k=3, min_score=0.3)
    result = chat.ask("Why does compound interest reward patience?")
    assert result.usage.latency_ms >= 0
    assert result.usage.model


def test_multi_turn_history_contextualizes_followup_and_prompt(persona_path, make_chunk):
    from persona_llm.generation.models import ChatTurn

    ExpertChat, InMemoryStore, FakeLLM, load_persona = _api()
    llm = FakeLLM(
        responses=[
            _llm_json(
                "Long horizons amplify compounding.",
                [{"chunk_id": "doc_a::0000", "quote": "Compound interest rewards patience"}],
            )
        ]
    )
    store = _store_with_data(InMemoryStore, make_chunk)
    chat = ExpertChat(load_persona(persona_path), store, llm, k=3, min_score=0.1)

    history = [
        ChatTurn(role="user", content="Tell me about compound interest and patience."),
        ChatTurn(role="assistant", content="Compound interest rewards patience over decades."),
    ]
    # Short follow-up without domain keywords should still retrieve via prior user turn
    result = chat.ask("Why does that matter?", history=history)
    assert result.refused is False
    assert [c.chunk_id for c in result.citations] == ["doc_a::0000"]
    assert "Recent conversation:" in llm.last_prompt
    assert "Tell me about compound interest and patience." in llm.last_prompt
