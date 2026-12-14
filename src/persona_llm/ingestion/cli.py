"""CLI for ingesting, validating, and chunking an expert's raw corpus.

Usage:
    uv run python -m persona_llm.ingestion.cli --expert my_expert
"""

from __future__ import annotations

import argparse
import logging
from collections import Counter
from pathlib import Path
from statistics import median

from pydantic import BaseModel

from persona_llm.config import get_settings
from persona_llm.ingestion.chunker import chunk_document
from persona_llm.ingestion.loaders import load_expert_documents
from persona_llm.ingestion.models import Chunk, Document
from persona_llm.ingestion.validator import ValidationReport, validate_documents

logger = logging.getLogger(__name__)


class IngestStats(BaseModel):
    """Summary statistics required by docs/DATA_SPEC.md section 6."""

    expert_id: str
    raw_docs: int
    valid_docs: int
    total_chunks: int
    chunk_len_min: int
    chunk_len_median: float
    chunk_len_max: int
    docs_by_year: dict[str, int]
    top_issue_codes: dict[str, int]


def _write_jsonl(path: Path, items: list[Document] | list[Chunk]) -> None:
    """Write a list of Pydantic models to a JSONL file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [item.model_dump_json() for item in items]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _compute_stats(
    expert_id: str,
    raw_count: int,
    report: ValidationReport,
    chunks: list[Chunk],
) -> IngestStats:
    """Compute required ingestion statistics from validation and chunking outputs."""
    lengths = [len(c.text) for c in chunks]
    year_counts = Counter(str(d.year) if d.year is not None else "unknown" for d in report.valid)
    issue_counts = Counter(i.code for i in report.issues)

    return IngestStats(
        expert_id=expert_id,
        raw_docs=raw_count,
        valid_docs=len(report.valid),
        total_chunks=len(chunks),
        chunk_len_min=min(lengths) if lengths else 0,
        chunk_len_median=float(median(lengths)) if lengths else 0.0,
        chunk_len_max=max(lengths) if lengths else 0,
        docs_by_year=dict(sorted(year_counts.items())),
        top_issue_codes=dict(issue_counts.most_common()),
    )


def _stats_markdown(stats: IngestStats) -> str:
    """Render ingestion and chunking statistics as Markdown sections."""
    lines: list[str] = [
        "",
        "## Ingestion & Chunking Statistics",
        "",
        f"- **Expert**: `{stats.expert_id}`",
        f"- **Documents (raw / valid)**: {stats.raw_docs} / {stats.valid_docs}",
        f"- **Total chunks**: {stats.total_chunks}",
        (
            f"- **Chunk length (chars) — min / median / max**: "
            f"{stats.chunk_len_min} / {stats.chunk_len_median:.1f} / {stats.chunk_len_max}"
        ),
        "",
        "### Documents by Year",
        "",
        "| Year | Documents |",
        "| --- | ---: |",
    ]
    for year, count in stats.docs_by_year.items():
        lines.append(f"| {year} | {count} |")

    lines.extend(["", "### Top Issue Codes", ""])
    if stats.top_issue_codes:
        lines.extend(["| Code | Count |", "| --- | ---: |"])
        for code, count in stats.top_issue_codes.items():
            lines.append(f"| `{code}` | {count} |")
    else:
        lines.append("None (0 issues).")

    return "\n".join(lines) + "\n"


def ingest_expert(
    expert_id: str,
    data_dir: Path | None = None,
    max_chars: int = 1500,
    overlap_chars: int = 200,
    min_chars: int = 200,
) -> IngestStats:
    """Run load -> validate -> chunk -> write outputs + validation report for one expert."""
    root_data = data_dir if data_dir is not None else get_settings().data_dir
    raw_dir = root_data / "raw" / expert_id
    processed_dir = root_data / "processed" / expert_id
    reports_dir = root_data / "reports"

    if not (raw_dir / "manifest.jsonl").exists():
        raise FileNotFoundError(f"Manifest not found: {raw_dir / 'manifest.jsonl'}")

    raw_docs = load_expert_documents(raw_dir)
    report = validate_documents(raw_docs, expert_id=expert_id, min_chars=min_chars)

    chunks: list[Chunk] = []
    for doc in report.valid:
        chunks.extend(chunk_document(doc, max_chars=max_chars, overlap_chars=overlap_chars))

    _write_jsonl(processed_dir / "documents.jsonl", report.valid)
    _write_jsonl(processed_dir / "chunks.jsonl", chunks)

    stats = _compute_stats(expert_id, len(raw_docs), report, chunks)
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"validation_{expert_id}.md"
    report_path.write_text(
        report.to_markdown() + _stats_markdown(stats),
        encoding="utf-8",
    )

    logger.info(
        "Ingested %s: docs=%d/%d valid, chunks=%d, len(min/med/max)=%d/%.1f/%d, issues=%s",
        expert_id,
        stats.valid_docs,
        stats.raw_docs,
        stats.total_chunks,
        stats.chunk_len_min,
        stats.chunk_len_median,
        stats.chunk_len_max,
        stats.top_issue_codes or "none",
    )
    logger.info("Wrote %s", processed_dir / "documents.jsonl")
    logger.info("Wrote %s", processed_dir / "chunks.jsonl")
    logger.info("Wrote %s", report_path)
    return stats


def main() -> None:
    """CLI entrypoint for `python -m persona_llm.ingestion.cli`."""
    parser = argparse.ArgumentParser(description="Ingest, validate, and chunk expert data.")
    parser.add_argument("--expert", required=True, help="Expert ID (e.g., my_expert).")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Root data directory (defaults to Settings.data_dir).",
    )
    parser.add_argument("--max-chars", type=int, default=1500, help="Max characters per chunk.")
    parser.add_argument("--overlap-chars", type=int, default=200, help="Overlap chars per chunk.")
    parser.add_argument("--min-chars", type=int, default=200, help="Minimum document length.")
    args = parser.parse_args()

    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    ingest_expert(
        expert_id=args.expert,
        data_dir=args.data_dir,
        max_chars=args.max_chars,
        overlap_chars=args.overlap_chars,
        min_chars=args.min_chars,
    )


if __name__ == "__main__":
    main()
