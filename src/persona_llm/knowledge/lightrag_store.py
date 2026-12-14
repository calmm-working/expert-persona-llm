"""Experimental Graph-RAG KnowledgeStore backed by lightrag-hku (T14)."""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal

from persona_llm.ingestion.models import Chunk
from persona_llm.knowledge.base import RetrievedChunk
from persona_llm.llm.base import Embedder, LLMClient

logger = logging.getLogger(__name__)

LightRAGMode = Literal["local", "global", "hybrid", "naive", "mix"]
RAGFactory = Callable[[Path, LLMClient, Embedder, int], Any]


def _run_coro_sync(coro: Awaitable[Any]) -> Any:
    """Execute an async coroutine safely from synchronous code."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    result: list[Any] = []
    error: list[BaseException] = []

    def _runner() -> None:
        try:
            result.append(asyncio.run(coro))
        except BaseException as exc:  # pragma: no cover - defensive
            error.append(exc)

    thread = threading.Thread(target=_runner, daemon=True)
    thread.start()
    thread.join()
    if error:
        raise error[0]
    return result[0]


def make_lightrag_llm_func(llm: LLMClient) -> Callable[..., Awaitable[str]]:
    """Wrap an `LLMClient` into the async callable expected by LightRAG."""

    async def _llm_func(
        prompt: str,
        system_prompt: str | None = None,
        history_messages: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> str:
        del kwargs
        parts: list[str] = []
        if history_messages:
            for msg in history_messages:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if content:
                    parts.append(f"{role}: {content}")
        parts.append(prompt)
        user_text = "\n\n".join(parts)
        text, _ = await asyncio.to_thread(
            llm.generate,
            system_prompt or "You are a helpful knowledge graph assistant.",
            user_text,
            None,
        )
        return text

    return _llm_func


def make_lightrag_embed_func(embedder: Embedder) -> Callable[[list[str]], Awaitable[Any]]:
    """Wrap an `Embedder` into the async batch embedding callable expected by LightRAG."""

    async def _embed_func(texts: list[str]) -> Any:
        vectors = await asyncio.to_thread(embedder.embed, list(texts))
        try:
            import numpy as np

            return np.asarray(vectors, dtype=float)
        except ImportError:  # pragma: no cover - numpy is bundled with chromadb/lightrag
            return vectors

    return _embed_func


def _default_rag_factory(
    expert_dir: Path,
    llm: LLMClient,
    embedder: Embedder,
    embedding_dim: int,
) -> Any:
    """Instantiate and initialize a real `lightrag.LightRAG` workspace."""
    try:
        from lightrag import LightRAG
        from lightrag.utils import EmbeddingFunc
    except ImportError as exc:  # pragma: no cover - only when optional extra missing
        raise ImportError(
            "lightrag-hku is not installed. Run `uv sync --extra graph` "
            "(or `./tasks.ps1 install-graph`) to enable LightRAGStore."
        ) from exc

    expert_dir.mkdir(parents=True, exist_ok=True)
    rag = LightRAG(
        working_dir=str(expert_dir),
        llm_model_func=make_lightrag_llm_func(llm),
        embedding_func=EmbeddingFunc(
            embedding_dim=embedding_dim,
            func=make_lightrag_embed_func(embedder),
            max_token_size=8192,
        ),
        llm_model_max_async=1,
        max_parallel_insert=1,
        embedding_func_max_async=1,
        entity_extract_max_gleaning=0,
    )
    if hasattr(rag, "initialize_storages"):
        from lightrag.kg.shared_storage import initialize_pipeline_status

        async def _init() -> None:
            await rag.initialize_storages()
            await initialize_pipeline_status()

        _run_coro_sync(_init())
    return rag


def _clamp_score(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


class LightRAGStore:
    """KnowledgeStore implementation backed by LightRAG with per-expert graph isolation."""

    def __init__(
        self,
        working_dir: Path,
        llm: LLMClient,
        embedder: Embedder,
        *,
        mode: LightRAGMode = "hybrid",
        embedding_dim: int | None = None,
        rag_factory: RAGFactory | None = None,
    ) -> None:
        self._working_dir = Path(working_dir)
        self._working_dir.mkdir(parents=True, exist_ok=True)
        self._llm = llm
        self._embedder = embedder
        self._mode: LightRAGMode = mode
        self._embedding_dim = embedding_dim
        self._rag_factory: RAGFactory = rag_factory or _default_rag_factory
        self._instances: dict[str, Any] = {}
        self._chunks_by_expert: dict[str, dict[str, Chunk]] = {}

    def _expert_dir(self, expert_id: str) -> Path:
        return self._working_dir / expert_id

    def _meta_path(self, expert_id: str) -> Path:
        return self._expert_dir(expert_id) / "chunks_meta.jsonl"

    def _resolve_embedding_dim(self) -> int:
        if self._embedding_dim is None:
            probe = self._embedder.embed(["dimension probe"])
            self._embedding_dim = len(probe[0]) if probe and probe[0] else 768
        return self._embedding_dim

    def _load_chunk_map(self, expert_id: str) -> dict[str, Chunk]:
        if expert_id in self._chunks_by_expert:
            return self._chunks_by_expert[expert_id]
        mapping: dict[str, Chunk] = {}
        meta_path = self._meta_path(expert_id)
        if meta_path.exists():
            for line in meta_path.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                chunk = Chunk.model_validate_json(stripped)
                mapping[chunk.chunk_id] = chunk
        self._chunks_by_expert[expert_id] = mapping
        return mapping

    def _save_chunk_map(self, expert_id: str, mapping: dict[str, Chunk]) -> None:
        expert_dir = self._expert_dir(expert_id)
        expert_dir.mkdir(parents=True, exist_ok=True)
        lines = [chunk.model_dump_json() for chunk in mapping.values()]
        self._meta_path(expert_id).write_text("\n".join(lines) + ("\n" if lines else ""), "utf-8")

    def _get_rag(self, expert_id: str) -> Any:
        if expert_id not in self._instances:
            dim = self._resolve_embedding_dim()
            self._instances[expert_id] = self._rag_factory(
                self._expert_dir(expert_id),
                self._llm,
                self._embedder,
                dim,
            )
        return self._instances[expert_id]

    def count(self, expert_id: str | None = None) -> int:
        """Return number of indexed chunks tracked in metadata."""
        if expert_id is not None:
            return len(self._load_chunk_map(expert_id))
        total = 0
        for child in self._working_dir.iterdir():
            if child.is_dir():
                total += len(self._load_chunk_map(child.name))
        return total

    def add(self, chunks: list[Chunk], *, skip_existing: bool = True) -> None:
        """Insert chunks into per-expert LightRAG graphs and persist chunk metadata."""
        if not chunks:
            return

        by_expert: dict[str, list[Chunk]] = {}
        for chunk in chunks:
            by_expert.setdefault(chunk.expert_id, []).append(chunk)

        for expert_id, expert_chunks in by_expert.items():
            mapping = self._load_chunk_map(expert_id)
            pending = (
                [c for c in expert_chunks if c.chunk_id not in mapping]
                if skip_existing
                else list(expert_chunks)
            )
            if not pending:
                logger.info(
                    "All %d chunks for expert=%s already indexed in LightRAG; skipping.",
                    len(expert_chunks),
                    expert_id,
                )
                continue

            rag = self._get_rag(expert_id)
            texts = [c.text for c in pending]
            ids = [c.chunk_id for c in pending]
            file_paths = [c.chunk_id for c in pending]
            rag.insert(texts, ids=ids, file_paths=file_paths)

            for chunk in pending:
                mapping[chunk.chunk_id] = chunk
            self._save_chunk_map(expert_id, mapping)
            logger.info(
                "Indexed %d/%d chunks into LightRAG (%s)",
                len(pending),
                len(expert_chunks),
                self._expert_dir(expert_id),
            )

    def _match_chunk(
        self,
        raw_entry: dict[str, Any],
        mapping: dict[str, Chunk],
    ) -> Chunk | None:
        for key in ("chunk_id", "file_path", "full_doc_id", "doc_id"):
            candidate = raw_entry.get(key)
            if isinstance(candidate, str) and candidate in mapping:
                return mapping[candidate]

        content = str(raw_entry.get("content") or raw_entry.get("text") or "").strip()
        if not content:
            return None
        for chunk in mapping.values():
            if content in chunk.text or chunk.text in content:
                return chunk
        return None

    def _query_raw_chunks(self, rag: Any, query: str, chunk_top_k: int) -> list[dict[str, Any]]:
        try:
            from lightrag import QueryParam

            param: Any = QueryParam(mode=self._mode, chunk_top_k=chunk_top_k)
        except ImportError:  # pragma: no cover - fallback for injected fake backend
            param = {"mode": self._mode, "chunk_top_k": chunk_top_k}

        response = rag.query_data(query, param=param)
        if not isinstance(response, dict):
            return []
        data = response.get("data")
        if isinstance(data, dict) and isinstance(data.get("chunks"), list):
            return [c for c in data["chunks"] if isinstance(c, dict)]
        if isinstance(response.get("chunks"), list):
            return [c for c in response["chunks"] if isinstance(c, dict)]
        return []

    def search(
        self,
        query: str,
        expert_id: str,
        k: int = 5,
        year: int | None = None,
    ) -> list[RetrievedChunk]:
        """Search the expert's LightRAG graph and return top-k matched Chunks."""
        if k <= 0:
            return []
        mapping = self._load_chunk_map(expert_id)
        if not mapping:
            return []

        rag = self._get_rag(expert_id)
        fetch_k = max(k * 4, 20) if year is not None else max(k * 2, 10)
        raw_chunks = self._query_raw_chunks(rag, query, chunk_top_k=fetch_k)

        results: list[RetrievedChunk] = []
        seen_ids: set[str] = set()
        for rank, entry in enumerate(raw_chunks):
            chunk = self._match_chunk(entry, mapping)
            if chunk is None or chunk.chunk_id in seen_ids:
                continue
            if year is not None and chunk.year != year:
                continue
            seen_ids.add(chunk.chunk_id)

            raw_score = entry.get("score", entry.get("similarity"))
            if isinstance(raw_score, (int, float)):
                score = _clamp_score(float(raw_score))
            else:
                score = _clamp_score(1.0 / (1.0 + 0.15 * rank))
            results.append(RetrievedChunk(chunk=chunk, score=score))

        results.sort(key=lambda item: item.score, reverse=True)
        return results[:k]
