"""Hybrid KnowledgeStore combining BM25 keyword search and vector search via RRF."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from rank_bm25 import BM25Plus

from persona_llm.ingestion.models import Chunk
from persona_llm.knowledge.base import KnowledgeStore, RetrievedChunk

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    """Tokenize text into lowercased alphanumeric terms for BM25."""
    return _TOKEN_RE.findall(text.lower())


class HybridStore:
    """KnowledgeStore fusing dense vector retrieval and BM25 using Reciprocal Rank Fusion (RRF)."""

    def __init__(
        self,
        vector_store: KnowledgeStore,
        *,
        rrf_k: int = 60,
        vector_weight: float = 0.5,
        bm25_weight: float = 0.5,
        data_dir: Path | None = None,
    ) -> None:
        if rrf_k <= 0:
            raise ValueError("rrf_k must be positive")
        if vector_weight < 0 or bm25_weight < 0 or (vector_weight + bm25_weight) <= 0:
            raise ValueError("vector_weight and bm25_weight must be non-negative with positive sum")

        self._vector_store = vector_store
        self._rrf_k = rrf_k
        self._vector_weight = vector_weight
        self._bm25_weight = bm25_weight
        self._data_dir = data_dir

        self._chunks_by_expert: dict[str, dict[str, Chunk]] = {}
        self._bm25_cache: dict[tuple[str, int | None], tuple[list[Chunk], BM25Plus]] = {}
        self._loaded_experts: set[str] = set()

    def add(self, chunks: list[Chunk]) -> None:
        """Add chunks to both the underlying vector store and the in-memory BM25 corpus."""
        if not chunks:
            return
        self._vector_store.add(chunks)
        touched_experts: set[str] = set()
        for chunk in chunks:
            bucket = self._chunks_by_expert.setdefault(chunk.expert_id, {})
            bucket[chunk.chunk_id] = chunk
            touched_experts.add(chunk.expert_id)

        for key in list(self._bm25_cache):
            if key[0] in touched_experts:
                del self._bm25_cache[key]

    def load_expert_chunks(self, expert_id: str, chunks_path: Path | None = None) -> int:
        """Load processed chunks from disk into the BM25 index without re-embedding vectors."""
        path = chunks_path
        if path is None:
            if self._data_dir is None:
                return 0
            path = self._data_dir / "processed" / expert_id / "chunks.jsonl"

        if not path.exists():
            logger.warning("BM25 chunks file not found for expert=%s at %s", expert_id, path)
            self._loaded_experts.add(expert_id)
            return 0

        bucket = self._chunks_by_expert.setdefault(expert_id, {})
        loaded = 0
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            chunk = Chunk.model_validate_json(line)
            bucket[chunk.chunk_id] = chunk
            loaded += 1

        self._loaded_experts.add(expert_id)
        for key in list(self._bm25_cache):
            if key[0] == expert_id:
                del self._bm25_cache[key]
        logger.info("Loaded %d chunks into BM25 index for expert=%s", loaded, expert_id)
        return loaded

    def _ensure_loaded(self, expert_id: str) -> None:
        if expert_id not in self._chunks_by_expert and expert_id not in self._loaded_experts:
            self.load_expert_chunks(expert_id)

    def _get_bm25(self, expert_id: str, year: int | None) -> tuple[list[Chunk], BM25Plus] | None:
        self._ensure_loaded(expert_id)
        cache_key = (expert_id, year)
        if cache_key in self._bm25_cache:
            return self._bm25_cache[cache_key]

        bucket = self._chunks_by_expert.get(expert_id)
        if not bucket:
            return None

        filtered = [c for c in bucket.values() if year is None or c.year == year]
        if not filtered:
            return None

        tokenized = [_tokenize(c.text) for c in filtered]
        bm25 = BM25Plus(tokenized, delta=0.0)
        self._bm25_cache[cache_key] = (filtered, bm25)
        return filtered, bm25

    def _bm25_search(self, query: str, expert_id: str, k: int, year: int | None) -> list[Chunk]:
        query_tokens = _tokenize(query)
        if not query_tokens:
            return []
        pair = self._get_bm25(expert_id, year)
        if pair is None:
            return []
        chunks, bm25 = pair
        scores = bm25.get_scores(query_tokens)
        ranked = [
            (float(score), chunk)
            for score, chunk in zip(scores, chunks, strict=True)
            if float(score) > 0.0
        ]
        ranked.sort(key=lambda item: (-item[0], item[1].chunk_id))
        return [chunk for _, chunk in ranked[:k]]

    def search(
        self,
        query: str,
        expert_id: str,
        k: int = 5,
        year: int | None = None,
    ) -> list[RetrievedChunk]:
        """Search vector and BM25 backends, fuse ranks via RRF, and normalize scores to [0, 1]."""
        if k <= 0:
            return []

        candidate_k = max(k * 3, 20)
        vector_hits = self._vector_store.search(
            query, expert_id=expert_id, k=candidate_k, year=year
        )
        bm25_hits = self._bm25_search(query, expert_id=expert_id, k=candidate_k, year=year)

        if not vector_hits and not bm25_hits:
            return []

        chunk_map: dict[str, Chunk] = {}
        rrf_scores: dict[str, float] = {}

        for rank, item in enumerate(vector_hits, start=1):
            cid = item.chunk.chunk_id
            chunk_map[cid] = item.chunk
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + self._vector_weight / (self._rrf_k + rank)

        for rank, chunk in enumerate(bm25_hits, start=1):
            cid = chunk.chunk_id
            chunk_map[cid] = chunk
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + self._bm25_weight / (self._rrf_k + rank)

        max_possible = (self._vector_weight + self._bm25_weight) / (self._rrf_k + 1)
        # Preserve RRF ordering while calibrating the top score to peak absolute vector
        # similarity so retrieval guardrails can reliably separate in-domain vs out-of-domain.
        if vector_hits:
            score_ceiling = max(item.score for item in vector_hits)
            denom = max(rrf_scores.values())
        else:
            score_ceiling = 1.0
            denom = max_possible
        results = [
            RetrievedChunk(
                chunk=chunk_map[cid],
                score=max(0.0, min(1.0, (raw_score / denom) * score_ceiling)),
            )
            for cid, raw_score in rrf_scores.items()
        ]
        results.sort(key=lambda item: (-item.score, item.chunk.chunk_id))
        return results[:k]
