"""Offline unit tests for LightRAGStore (task T14)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from persona_llm.knowledge.base import KnowledgeStore
from persona_llm.knowledge.lightrag_store import (
    LightRAGStore,
    make_lightrag_embed_func,
    make_lightrag_llm_func,
)
from persona_llm.llm.fake import FakeEmbedder, FakeLLM


class _FakeLightRAGBackend:
    """In-memory fake mimicking LightRAG.insert() and LightRAG.query_data()."""

    def __init__(self, expert_dir: Path) -> None:
        self.expert_dir = expert_dir
        self.inserted: list[tuple[str, str]] = []

    def insert(
        self,
        texts: list[str],
        ids: list[str] | None = None,
        file_paths: list[str] | None = None,
    ) -> None:
        for idx, text in enumerate(texts):
            cid = ids[idx] if ids else (file_paths[idx] if file_paths else str(idx))
            self.inserted.append((cid, text))

    def query_data(self, query: str, param: Any = None) -> dict[str, Any]:
        del param
        q_tokens = set(query.lower().split())
        scored: list[tuple[float, str, str]] = []
        for cid, text in self.inserted:
            t_tokens = set(text.lower().split())
            overlap = len(q_tokens & t_tokens)
            if overlap > 0:
                scored.append((overlap / max(len(q_tokens), 1), cid, text))
        scored.sort(key=lambda item: item[0], reverse=True)
        return {
            "status": "success",
            "data": {
                "chunks": [
                    {"file_path": cid, "content": text, "score": score}
                    for score, cid, text in scored
                ]
            },
        }


def test_lightrag_store_implements_protocol_and_isolates_experts(tmp_path: Path, make_chunk):
    backends: dict[str, _FakeLightRAGBackend] = {}

    def factory(expert_dir: Path, llm: Any, embedder: Any, dim: int) -> _FakeLightRAGBackend:
        del llm, embedder, dim
        backend = _FakeLightRAGBackend(expert_dir)
        backends[expert_dir.name] = backend
        return backend

    store = LightRAGStore(
        working_dir=tmp_path / "lightrag",
        llm=FakeLLM(["ok"]),
        embedder=FakeEmbedder(dim=16),
        rag_factory=factory,
    )
    assert isinstance(store, KnowledgeStore)

    chunks = [
        make_chunk("a1::0000", expert_id="exp_a", year=2020, text="insurance float discipline"),
        make_chunk("a2::0000", expert_id="exp_a", year=2023, text="insurance float record"),
        make_chunk("b1::0000", expert_id="exp_b", year=2023, text="insurance float unrelated"),
    ]
    store.add(chunks)
    # Re-adding with skip_existing=True should not insert duplicates
    store.add(chunks, skip_existing=True)

    assert set(backends.keys()) == {"exp_a", "exp_b"}
    assert len(backends["exp_a"].inserted) == 2
    assert store.count("exp_a") == 2
    assert store.count("exp_b") == 1

    hits = store.search("insurance float", expert_id="exp_a", k=5)
    assert len(hits) == 2
    assert all(h.chunk.expert_id == "exp_a" for h in hits)
    assert all(0.0 <= h.score <= 1.0 for h in hits)

    hits_2023 = store.search("insurance float", expert_id="exp_a", k=5, year=2023)
    assert [h.chunk.chunk_id for h in hits_2023] == ["a2::0000"]


def test_lightrag_async_adapters_wrap_llm_and_embedder():
    llm = FakeLLM(["graph response"])
    embedder = FakeEmbedder(dim=12)

    llm_fn = make_lightrag_llm_func(llm)
    embed_fn = make_lightrag_embed_func(embedder)

    out = asyncio.run(
        llm_fn(
            "extract entities",
            system_prompt="sys",
            history_messages=[{"role": "user", "content": "hi"}],
        )
    )
    assert out == "graph response"
    assert llm.calls == 1

    vectors = asyncio.run(embed_fn(["hello", "world"]))
    assert len(vectors) == 2
    assert len(vectors[0]) == 12
