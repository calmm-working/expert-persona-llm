"""Core interfaces for knowledge retrieval stores."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from persona_llm.ingestion.models import Chunk


class RetrievedChunk(BaseModel):
    """A retrieved chunk paired with its normalized relevance score in [0, 1]."""

    chunk: Chunk
    score: float = Field(ge=0.0, le=1.0)


@runtime_checkable
class KnowledgeStore(Protocol):
    """Protocol implemented by all retrieval backends (InMemory, Chroma, Hybrid, LightRAG)."""

    def add(self, chunks: list[Chunk]) -> None:
        """Insert or update chunks in the store."""
        ...

    def search(
        self,
        query: str,
        expert_id: str,
        k: int = 5,
        year: int | None = None,
    ) -> list[RetrievedChunk]:
        """Search chunks for an expert, optionally filtered by year, returning top-k results."""
        ...
