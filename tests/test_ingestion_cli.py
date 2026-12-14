"""Unit tests for ingestion.cli (task T04)."""

import shutil
from pathlib import Path

from persona_llm.ingestion.cli import ingest_expert
from persona_llm.ingestion.models import Chunk, Document


def test_ingest_expert_writes_processed_files_and_report(
    tmp_path: Path, fixtures_dir: Path
) -> None:
    """ingest_expert generates documents.jsonl, chunks.jsonl, and validation report."""
    raw_target = tmp_path / "raw" / "test_expert"
    shutil.copytree(fixtures_dir / "raw", raw_target)

    stats = ingest_expert(
        expert_id="test_expert",
        data_dir=tmp_path,
        max_chars=500,
        overlap_chars=50,
        min_chars=20,
    )

    docs_path = tmp_path / "processed" / "test_expert" / "documents.jsonl"
    chunks_path = tmp_path / "processed" / "test_expert" / "chunks.jsonl"
    report_path = tmp_path / "reports" / "validation_test_expert.md"

    assert docs_path.exists()
    assert chunks_path.exists()
    assert report_path.exists()

    docs = [Document.model_validate_json(ln) for ln in docs_path.read_text().splitlines() if ln]
    chunks = [Chunk.model_validate_json(ln) for ln in chunks_path.read_text().splitlines() if ln]

    assert stats.raw_docs == 2
    assert stats.valid_docs == 2
    assert len(docs) == 2
    assert stats.total_chunks == len(chunks) >= 2
    assert stats.chunk_len_min > 0
    assert stats.chunk_len_max <= 500
    assert stats.docs_by_year == {"1995": 1, "2024": 1}

    report_md = report_path.read_text(encoding="utf-8")
    assert "Ingestion & Chunking Statistics" in report_md
    assert "Documents by Year" in report_md
    assert "Top Issue Codes" in report_md
