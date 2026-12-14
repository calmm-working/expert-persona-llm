"""Unit tests for FastAPI endpoints using TestClient + FakeLLM + InMemoryStore (task T16)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from persona_llm.api.app import create_app
from persona_llm.knowledge.memory_store import InMemoryStore
from persona_llm.llm.fake import FakeLLM
from persona_llm.persona.schema import PersonaConfig
from persona_llm.pipeline import ExpertChat


def _make_client(
    tmp_path: Path,
    persona_path: Path,
    make_chunk,
    responses: list[str],
) -> tuple[TestClient, FakeLLM]:
    experts_dir = tmp_path / "experts"
    experts_dir.mkdir()
    (experts_dir / "test_expert.yaml").write_text(
        persona_path.read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    store = InMemoryStore()
    store.add(
        [
            make_chunk(
                "doc_a::0000",
                "Compound interest rewards patience over many decades.",
                expert_id="test_expert",
                year=2020,
            ),
        ]
    )
    llm = FakeLLM(responses=responses)

    def _factory(persona: PersonaConfig) -> ExpertChat:
        return ExpertChat(persona=persona, store=store, llm=llm, k=3, min_score=0.3)

    app = create_app(experts_dir=experts_dir, chat_factory=_factory)
    return TestClient(app), llm


def test_health_and_list_experts(tmp_path, persona_path, make_chunk):
    client, _ = _make_client(tmp_path, persona_path, make_chunk, responses=[])

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    resp = client.get("/experts")
    assert resp.status_code == 200
    experts = resp.json()
    assert len(experts) == 1
    assert experts[0]["expert_id"] == "test_expert"
    assert experts[0]["display_name"] == "Test Expert"


def test_ask_returns_grounded_answer_and_handles_errors(tmp_path, persona_path, make_chunk):
    payload = json.dumps(
        {
            "answer": "Patience lets compounding work.",
            "citations": [
                {"chunk_id": "doc_a::0000", "quote": "Compound interest rewards patience"}
            ],
            "refused": False,
            "refusal_reason": None,
        }
    )
    client, llm = _make_client(tmp_path, persona_path, make_chunk, responses=[payload])

    resp = client.post(
        "/ask",
        json={
            "expert_id": "test_expert",
            "question": "Why does compound interest reward patience?",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["refused"] is False
    assert data["answer"] == "Patience lets compounding work."
    assert data["citations"] == [
        {"chunk_id": "doc_a::0000", "quote": "Compound interest rewards patience"}
    ]
    assert llm.calls == 1

    # Unknown expert -> 404
    not_found = client.post("/ask", json={"expert_id": "nobody", "question": "Hi?"})
    assert not_found.status_code == 404

    # Blank question -> 422
    blank = client.post("/ask", json={"expert_id": "test_expert", "question": "   "})
    assert blank.status_code == 422


def test_ask_stream_emits_token_and_done_sse_events(tmp_path, persona_path, make_chunk):
    payload = json.dumps(
        {
            "answer": "Compound interest rewards patience over long horizons.",
            "citations": [
                {"chunk_id": "doc_a::0000", "quote": "Compound interest rewards patience"}
            ],
            "refused": False,
            "refusal_reason": None,
        }
    )
    client, _ = _make_client(tmp_path, persona_path, make_chunk, responses=[payload])

    resp = client.post(
        "/ask/stream",
        json={"expert_id": "test_expert", "question": "How does compound interest work?"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")

    events: list[tuple[str, dict]] = []
    for block in resp.text.strip().split("\n\n"):
        lines = block.splitlines()
        ev = lines[0].removeprefix("event: ").strip()
        data = json.loads(lines[1].removeprefix("data: ").strip())
        events.append((ev, data))

    token_text = "".join(data["text"] for ev, data in events if ev == "token")
    done_events = [data for ev, data in events if ev == "done"]

    assert token_text == "Compound interest rewards patience over long horizons."
    assert len(done_events) == 1
    assert done_events[0]["citations"][0]["chunk_id"] == "doc_a::0000"
    assert done_events[0]["refused"] is False


def test_ask_accepts_multi_turn_history(tmp_path, persona_path, make_chunk):
    payload = json.dumps(
        {
            "answer": "Patience lets compounding work over decades.",
            "citations": [
                {"chunk_id": "doc_a::0000", "quote": "Compound interest rewards patience"}
            ],
            "refused": False,
            "refusal_reason": None,
        }
    )
    client, llm = _make_client(tmp_path, persona_path, make_chunk, responses=[payload])

    resp = client.post(
        "/ask",
        json={
            "expert_id": "test_expert",
            "question": "Can you elaborate?",
            "history": [
                {"role": "user", "content": "What about compound interest and patience?"},
                {"role": "assistant", "content": "Compound interest rewards patience."},
            ],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["refused"] is False
    assert "Recent conversation:" in llm.last_prompt
