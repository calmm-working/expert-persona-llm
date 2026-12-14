"""Persistent ChromaDB-backed vector KnowledgeStore."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import chromadb

from persona_llm.ingestion.models import Chunk
from persona_llm.knowledge.base import RetrievedChunk
from persona_llm.llm.base import Embedder

logger = logging.getLogger(__name__)


def _chunk_to_metadata(chunk: Chunk) -> dict[str, str | int]:
    """Serialize Chunk fields to Chroma-compatible scalar metadata (omitting None)."""
    meta: dict[str, str | int] = {
        "doc_id": chunk.doc_id,
        "expert_id": chunk.expert_id,
        "title": chunk.title,
        "source_url": chunk.source_url,
    }
    if chunk.section is not None:
        meta["section"] = chunk.section
    if chunk.year is not None:
        meta["year"] = int(chunk.year)
    return meta


def _metadata_to_chunk(chunk_id: str, text: str, meta: dict[str, Any]) -> Chunk:
    """Reconstruct a Chunk model from stored Chroma document and metadata."""
    raw_year = meta.get("year")
    year = int(raw_year) if raw_year is not None else None
    raw_section = meta.get("section")
    section = str(raw_section) if raw_section is not None else None
    return Chunk(
        chunk_id=chunk_id,
        doc_id=str(meta["doc_id"]),
        expert_id=str(meta["expert_id"]),
        text=text,
        section=section,
        title=str(meta["title"]),
        source_url=str(meta["source_url"]),
        year=year,
    )


def _cosine_distance_to_score(distance: float) -> float:
    """Convert Chroma cosine distance (1 - cos_sim in [0, 2]) to a score in [0, 1]."""
    similarity = 1.0 - float(distance)
    return max(0.0, min(1.0, similarity))


class ChromaStore:
    """Local persistent vector store backed by ChromaDB with cosine similarity."""

    def __init__(
        self,
        persist_dir: str | Path,
        embedder: Embedder,
        collection_name: str = "expert_chunks",
        batch_size: int = 100,
    ) -> None:
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        self._persist_dir = Path(persist_dir)
        self._persist_dir.mkdir(parents=True, exist_ok=True)
        self._embedder = embedder
        self._batch_size = batch_size
        self._client = chromadb.PersistentClient(path=str(self._persist_dir))
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def add(self, chunks: list[Chunk], *, skip_existing: bool = False) -> None:
        """Embed and upsert chunks into the persistent Chroma collection in batches."""
        if not chunks:
            return

        pending = chunks
        if skip_existing:
            existing_ids: set[str] = set()
            all_ids = [c.chunk_id for c in chunks]
            for start in range(0, len(all_ids), self._batch_size):
                res = self._collection.get(
                    ids=all_ids[start : start + self._batch_size], include=[]
                )
                existing_ids.update(res.get("ids") or [])
            pending = [c for c in chunks if c.chunk_id not in existing_ids]
            if existing_ids:
                logger.info(
                    "Skipping %d already-indexed chunks; %d remaining",
                    len(existing_ids),
                    len(pending),
                )
            if not pending:
                return

        total = len(pending)
        for start in range(0, total, self._batch_size):
            batch = pending[start : start + self._batch_size]
            texts = [c.text for c in batch]
            embeddings = self._embedder.embed(texts)
            self._collection.upsert(
                ids=[c.chunk_id for c in batch],
                embeddings=embeddings,  # type: ignore[arg-type]
                documents=texts,
                metadatas=[_chunk_to_metadata(c) for c in batch],  # type: ignore[arg-type]
            )
            logger.info(
                "Indexed %d/%d chunks into Chroma (%s)",
                min(start + len(batch), total),
                total,
                self._persist_dir,
            )

    def count(self, expert_id: str | None = None) -> int:
        """Return total indexed chunks, optionally filtered by expert_id."""
        if expert_id is None:
            return int(self._collection.count())
        result = self._collection.get(where={"expert_id": expert_id}, include=[])
        return len(result.get("ids") or [])

    def search(
        self,
        query: str,
        expert_id: str,
        k: int = 5,
        year: int | None = None,
    ) -> list[RetrievedChunk]:
        """Search indexed chunks by vector similarity with expert_id and optional year filter."""
        if k <= 0:
            return []

        total_count = int(self._collection.count())
        if total_count == 0:
            return []

        where: dict[str, Any]
        if year is not None:
            where = {"$and": [{"expert_id": expert_id}, {"year": int(year)}]}
        else:
            where = {"expert_id": expert_id}

        matching = self._collection.get(where=where, include=[])
        matching_count = len(matching.get("ids") or [])
        if matching_count == 0:
            return []

        query_embedding = self._embedder.embed([query])[0]
        raw = self._collection.query(
            query_embeddings=[query_embedding],  # type: ignore[arg-type]
            n_results=min(k, matching_count),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        ids_list = (raw.get("ids") or [[]])[0]
        docs_list = (raw.get("documents") or [[]])[0]
        metas_list = (raw.get("metadatas") or [[]])[0]
        dists_list = (raw.get("distances") or [[]])[0]

        results: list[RetrievedChunk] = []
        for chunk_id, doc_text, meta, dist in zip(
            ids_list, docs_list, metas_list, dists_list, strict=True
        ):
            if doc_text is None or meta is None:
                continue
            chunk = _metadata_to_chunk(chunk_id, doc_text, dict(meta))
            score = _cosine_distance_to_score(float(dist))
            results.append(RetrievedChunk(chunk=chunk, score=score))

        results.sort(key=lambda item: (-item.score, item.chunk.chunk_id))
        return results[:k]
