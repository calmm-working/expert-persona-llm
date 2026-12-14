"""Dependency-free keyword-overlap KnowledgeStore for unit tests."""

from __future__ import annotations

import re

from persona_llm.ingestion.models import Chunk
from persona_llm.knowledge.base import RetrievedChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> set[str]:
    """Return lowercased alphanumeric tokens from text."""
    return set(_TOKEN_RE.findall(text.lower()))


class InMemoryStore:
    """In-memory KnowledgeStore scoring chunks by fraction of matched query terms."""

    def __init__(self) -> None:
        self._chunks: dict[str, Chunk] = {}
        self._tokens: dict[str, set[str]] = {}

    def add(self, chunks: list[Chunk]) -> None:
        """Upsert chunks into memory and precompute their token sets."""
        for chunk in chunks:
            self._chunks[chunk.chunk_id] = chunk
            self._tokens[chunk.chunk_id] = _tokenize(chunk.text)

    def search(
        self,
        query: str,
        expert_id: str,
        k: int = 5,
        year: int | None = None,
    ) -> list[RetrievedChunk]:
        """Search chunks matching expert_id (and optional year), scored in [0, 1]."""
        if k <= 0:
            return []

        query_terms = _tokenize(query)
        scored: list[RetrievedChunk] = []

        for chunk_id, chunk in self._chunks.items():
            if chunk.expert_id != expert_id:
                continue
            if year is not None and chunk.year != year:
                continue

            if not query_terms:
                score = 0.0
            else:
                chunk_terms = self._tokens[chunk_id]
                score = len(query_terms & chunk_terms) / len(query_terms)

            scored.append(RetrievedChunk(chunk=chunk, score=score))

        scored.sort(key=lambda item: (-item.score, item.chunk.chunk_id))
        return scored[:k]
