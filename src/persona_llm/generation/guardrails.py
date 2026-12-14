"""Retrieval threshold and verbatim citation verification guardrails."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from persona_llm.generation.models import Citation, ExpertAnswer
from persona_llm.knowledge.base import RetrievedChunk

_WS_RE = re.compile(r"\s+")


def _normalize_text(text: str) -> str:
    """Collapse whitespace and lowercase text for tolerant verbatim quote matching."""
    return _WS_RE.sub(" ", text.strip()).lower()


def should_refuse(retrieved: list[RetrievedChunk], min_score: float) -> bool:
    """Return True if no chunks were retrieved or the highest score is below `min_score`."""
    if not retrieved:
        return True
    best_score = max(item.score for item in retrieved)
    return best_score < min_score


def is_valid_citation(
    citation: Citation,
    retrieved_by_id: dict[str, RetrievedChunk],
) -> bool:
    """Return True iff `citation.chunk_id` was retrieved and its quote appears in that chunk."""
    match = retrieved_by_id.get(citation.chunk_id)
    if match is None:
        return False
    norm_quote = _normalize_text(citation.quote)
    if not norm_quote:
        return False
    norm_chunk = _normalize_text(match.chunk.text)
    return norm_quote in norm_chunk


def invalid_citations(
    answer: ExpertAnswer,
    retrieved: list[RetrievedChunk],
) -> list[str]:
    """Return chunk_ids of all invalid citations in `answer`."""
    retrieved_by_id = {item.chunk.chunk_id: item for item in retrieved}
    return [
        citation.chunk_id
        for citation in answer.citations
        if not is_valid_citation(citation, retrieved_by_id)
    ]


def filter_valid_citations(
    citations: list[Citation],
    retrieved: list[RetrievedChunk],
) -> tuple[list[Citation], list[str]]:
    """Split citations into `(valid_citations, dropped_chunk_ids)`."""
    retrieved_by_id = {item.chunk.chunk_id: item for item in retrieved}
    valid: list[Citation] = []
    dropped: list[str] = []
    for citation in citations:
        if is_valid_citation(citation, retrieved_by_id):
            valid.append(citation)
        else:
            dropped.append(citation.chunk_id)
    return valid, dropped


@dataclass(frozen=True)
class ThresholdEvalResult:
    """Evaluation summary for a candidate guardrail `min_score` threshold."""

    min_score: float
    trap_refusal_rate: float
    false_refusal_rate: float
    trap_count: int
    in_domain_count: int


def tune_min_score(
    samples: Sequence[tuple[float, bool]],
    *,
    candidates: Sequence[float] | None = None,
    max_false_refusal: float = 0.10,
) -> ThresholdEvalResult:
    """Select the best `min_score` from dev-set `(best_retrieval_score, must_refuse)` pairs.

    Prioritizes candidates with `false_refusal_rate <= max_false_refusal`, maximizing
    `trap_refusal_rate` and breaking ties by lower `false_refusal_rate` then lower threshold.
    """
    if not samples:
        raise ValueError("samples must not be empty")

    grid = (
        list(candidates)
        if candidates is not None
        else [round(step * 0.05, 2) for step in range(1, 19)]
    )
    if not grid:
        raise ValueError("candidates must not be empty")

    trap_scores = [score for score, must_refuse in samples if must_refuse]
    in_domain_scores = [score for score, must_refuse in samples if not must_refuse]

    results: list[ThresholdEvalResult] = []
    for threshold in grid:
        trap_refused = sum(1 for s in trap_scores if s < threshold)
        false_refused = sum(1 for s in in_domain_scores if s < threshold)
        trap_rate = trap_refused / len(trap_scores) if trap_scores else 1.0
        false_rate = false_refused / len(in_domain_scores) if in_domain_scores else 0.0
        results.append(
            ThresholdEvalResult(
                min_score=threshold,
                trap_refusal_rate=trap_rate,
                false_refusal_rate=false_rate,
                trap_count=len(trap_scores),
                in_domain_count=len(in_domain_scores),
            )
        )

    feasible = [r for r in results if r.false_refusal_rate <= max_false_refusal]
    pool = feasible if feasible else results
    return max(
        pool,
        key=lambda r: (r.trap_refusal_rate, -r.false_refusal_rate, -r.min_score),
    )
