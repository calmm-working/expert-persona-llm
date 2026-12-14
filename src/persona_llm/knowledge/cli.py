"""CLI to index processed expert chunks into a configured KnowledgeStore."""

from __future__ import annotations

import argparse
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from persona_llm.config import Settings, get_settings
from persona_llm.ingestion.models import Chunk
from persona_llm.knowledge.chroma_store import ChromaStore
from persona_llm.knowledge.lightrag_store import LightRAGStore
from persona_llm.llm.base import Embedder, LLMClient
from persona_llm.llm.gemini import GeminiClient, GeminiEmbedder

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexStats:
    """Summary metrics returned after indexing an expert's chunks."""

    expert_id: str
    store_type: str
    chunks_indexed: int
    total_expert_chunks: int
    index_dir: Path
    elapsed_seconds: float


def load_chunks_jsonl(path: Path) -> list[Chunk]:
    """Load Chunk records from a JSONL file produced by ingestion."""
    if not path.exists():
        raise FileNotFoundError(f"Chunks file not found: {path}. Run ingest for this expert first.")
    chunks: list[Chunk] = []
    for line_no, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            chunks.append(Chunk.model_validate_json(line))
        except Exception as exc:
            raise ValueError(f"Invalid chunk JSON at {path}:{line_no}: {exc}") from exc
    return chunks


def _load_store_type(config_path: Path | None) -> str:
    """Read `retrieval.store` from a version config YAML (defaults to 'chroma')."""
    if config_path is None:
        return "chroma"
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    data: Any = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    retrieval = data.get("retrieval") or {}
    return str(retrieval.get("store", "chroma"))


def index_expert(
    expert_id: str,
    config_path: Path | None = None,
    data_dir: Path | None = None,
    index_dir: Path | None = None,
    embedder: Embedder | None = None,
    llm: LLMClient | None = None,
    settings: Settings | None = None,
    resume: bool = True,
) -> IndexStats:
    """Load processed chunks for `expert_id` and index them into the configured store."""
    cfg = settings or get_settings()
    resolved_data_dir = data_dir or cfg.data_dir
    resolved_index_dir = index_dir or cfg.index_dir
    store_type = _load_store_type(config_path)

    if store_type not in {"chroma", "hybrid", "lightrag"}:
        raise ValueError(
            f"Unsupported store type '{store_type}' for this indexer "
            "(supported: chroma, hybrid, lightrag)."
        )

    chunks_path = resolved_data_dir / "processed" / expert_id / "chunks.jsonl"
    chunks = load_chunks_jsonl(chunks_path)

    active_embedder = embedder or GeminiEmbedder(settings=cfg)
    if store_type == "lightrag":
        store_dir = resolved_index_dir / "lightrag"
        active_llm = llm or GeminiClient(model=cfg.light_model, settings=cfg)
        store: Any = LightRAGStore(
            working_dir=store_dir,
            llm=active_llm,
            embedder=active_embedder,
        )
    else:
        store_dir = resolved_index_dir / "chroma"
        store = ChromaStore(persist_dir=store_dir, embedder=active_embedder)

    t0 = time.perf_counter()
    store.add(chunks, skip_existing=resume)
    elapsed = time.perf_counter() - t0

    total_for_expert = store.count(expert_id=expert_id)
    logger.info(
        "Finished indexing expert=%s store=%s chunks=%d total_in_store=%d elapsed=%.2fs",
        expert_id,
        store_type,
        len(chunks),
        total_for_expert,
        elapsed,
    )
    return IndexStats(
        expert_id=expert_id,
        store_type=store_type,
        chunks_indexed=len(chunks),
        total_expert_chunks=total_for_expert,
        index_dir=store_dir,
        elapsed_seconds=elapsed,
    )


def main(argv: list[str] | None = None) -> int:
    """Entry point for `python -m persona_llm.knowledge.cli`."""
    parser = argparse.ArgumentParser(description="Index expert chunks into a KnowledgeStore.")
    parser.add_argument("--expert", required=True, help="Expert ID (e.g. my_expert)")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/v1_baseline.yaml"),
        help="Path to experiment config YAML",
    )
    parser.add_argument(
        "--reindex",
        action="store_true",
        help="Re-embed and overwrite chunks that are already indexed",
    )
    args = parser.parse_args(argv)

    cfg = get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    stats = index_expert(
        expert_id=args.expert,
        config_path=args.config,
        settings=cfg,
        resume=not args.reindex,
    )
    logger.info(
        "Index summary: expert=%s chunks=%d total_expert_chunks=%d dir=%s elapsed=%.2fs",
        stats.expert_id,
        stats.chunks_indexed,
        stats.total_expert_chunks,
        stats.index_dir,
        stats.elapsed_seconds,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
