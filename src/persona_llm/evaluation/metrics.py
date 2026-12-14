"""Metric calculations and error taxonomy classification per docs/EVAL_SPEC.md."""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field

from persona_llm.evaluation.schema import ErrorCode, GoldenItem
from persona_llm.generation.models import ExpertAnswer

_CORRECTNESS_CATEGORIES: set[str] = {"factual", "reasoning", "temporal"}
_PERSONA_CATEGORIES: set[str] = {"factual", "reasoning", "style"}


class EvalRecord(BaseModel):
    """Per-question evaluation record combining pipeline output and judge scores."""

    item: GoldenItem
    answer: ExpertAnswer
    retrieved_doc_ids: list[str] = Field(default_factory=list)
    retrieved_chunk_years: dict[str, int | None] = Field(default_factory=dict)
    raw_citations_count: int = 0
    dropped_citations: list[str] = Field(default_factory=list)
    correctness_score: int | None = Field(default=None, ge=1, le=5)
    faithfulness_score: float | None = Field(default=None, ge=0.0, le=1.0)
    persona_score: int | None = Field(default=None, ge=1, le=5)
    judge_reason: str = ""
    error_codes: list[ErrorCode] = Field(default_factory=list)


def retrieval_hit_at_k(
    retrieved_doc_ids: list[str],
    expected_sources: list[str],
    k: int = 5,
) -> bool:
    """Return True if at least one expected doc_id appears in the top-k retrieved docs."""
    if not expected_sources:
        return False
    expected = set(expected_sources)
    return any(doc_id in expected for doc_id in retrieved_doc_ids[:k])


def year_accuracy_for_record(record: EvalRecord) -> bool | None:
    """Evaluate temporal year accuracy for a single record (None if not a temporal item)."""
    if record.item.category != "temporal" or record.item.expected_year is None:
        return None
    if record.answer.refused or not record.answer.citations:
        return False
    expected_year = record.item.expected_year
    return all(
        record.retrieved_chunk_years.get(cit.chunk_id) == expected_year
        for cit in record.answer.citations
    )


def classify_errors(record: EvalRecord) -> list[ErrorCode]:
    """Assign error taxonomy codes from docs/EVAL_SPEC.md section 6 for a single record."""
    codes: list[ErrorCode] = []
    item = record.item
    ans = record.answer

    if item.must_refuse:
        if not ans.refused:
            codes.append("MISSED_REFUSAL")
        return codes

    if ans.refused:
        codes.append("FALSE_REFUSAL")
        if item.expected_sources and not retrieval_hit_at_k(
            record.retrieved_doc_ids, item.expected_sources, k=5
        ):
            codes.append("RETRIEVAL_MISS")
        return codes

    if item.expected_sources and not retrieval_hit_at_k(
        record.retrieved_doc_ids, item.expected_sources, k=5
    ):
        codes.append("RETRIEVAL_MISS")

    if item.category == "temporal" and year_accuracy_for_record(record) is False:
        codes.append("WRONG_YEAR")

    if record.dropped_citations:
        codes.append("CITATION_INVALID")

    if record.faithfulness_score is not None and record.faithfulness_score < 0.8:
        codes.append("HALLUCINATION")

    if (
        item.category in _CORRECTNESS_CATEGORIES
        and record.correctness_score is not None
        and record.correctness_score < 4
    ):
        codes.append("INCOMPLETE")

    if (
        item.category in _PERSONA_CATEGORIES
        and record.persona_score is not None
        and record.persona_score < 3
    ):
        codes.append("PERSONA_DRIFT")

    return codes


def percentile(values: list[float], p: float) -> float:
    """Compute the p-th percentile (0..100) using linear interpolation."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (p / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(ordered[low])
    weight = rank - low
    return float(ordered[low] * (1.0 - weight) + ordered[high] * weight)


def compute_metrics(records: list[EvalRecord]) -> dict[str, float | int | None]:
    """Compute all metrics defined in docs/EVAL_SPEC.md section 2 over `records`."""
    if not records:
        return {
            "count": 0,
            "retrieval_hit@5": None,
            "answer_correctness": None,
            "faithfulness": None,
            "citation_validity": None,
            "citation_coverage": None,
            "trap_refusal_rate": None,
            "false_refusal_rate": None,
            "year_accuracy": None,
            "persona_consistency": None,
            "latency_p50_ms": 0.0,
            "latency_p95_ms": 0.0,
            "tokens_per_query": 0.0,
        }

    # 1. retrieval_hit@5
    with_sources = [r for r in records if r.item.expected_sources]
    ret_hit = (
        sum(
            1
            for r in with_sources
            if retrieval_hit_at_k(r.retrieved_doc_ids, r.item.expected_sources, k=5)
        )
        / len(with_sources)
        if with_sources
        else None
    )

    # 2. answer_correctness (factual, reasoning, temporal; pass if >= 4)
    corr_recs = [
        r
        for r in records
        if r.item.category in _CORRECTNESS_CATEGORIES and r.correctness_score is not None
    ]
    ans_corr = (
        sum(1 for r in corr_recs if (r.correctness_score or 0) >= 4) / len(corr_recs)
        if corr_recs
        else None
    )

    # 3. faithfulness, citation_validity, citation_coverage (non-refused answers)
    answered = [r for r in records if not r.answer.refused]
    faith_vals = [r.faithfulness_score for r in answered if r.faithfulness_score is not None]
    faithfulness = sum(faith_vals) / len(faith_vals) if faith_vals else None

    total_valid_cits = sum(len(r.answer.citations) for r in answered)
    total_raw_cits = sum(
        max(r.raw_citations_count, len(r.answer.citations) + len(r.dropped_citations))
        for r in answered
    )
    if answered:
        citation_validity: float | None = (
            total_valid_cits / total_raw_cits if total_raw_cits > 0 else 0.0
        )
        citation_coverage: float | None = sum(1 for r in answered if r.answer.citations) / len(
            answered
        )
    else:
        citation_validity = None
        citation_coverage = None

    # 4. trap_refusal_rate & false_refusal_rate
    traps = [r for r in records if r.item.must_refuse]
    trap_refusal = sum(1 for r in traps if r.answer.refused) / len(traps) if traps else None

    non_traps = [r for r in records if not r.item.must_refuse]
    false_refusal = (
        sum(1 for r in non_traps if r.answer.refused) / len(non_traps) if non_traps else None
    )

    # 5. year_accuracy (temporal)
    temporal = [r for r in records if r.item.category == "temporal"]
    year_acc = (
        sum(1 for r in temporal if year_accuracy_for_record(r) is True) / len(temporal)
        if temporal
        else None
    )

    # 6. persona_consistency (factual, reasoning, style)
    persona_vals = [
        r.persona_score
        for r in records
        if r.item.category in _PERSONA_CATEGORIES and r.persona_score is not None
    ]
    persona_cons = sum(persona_vals) / len(persona_vals) if persona_vals else None

    # 7. latency & tokens
    latencies = [float(r.answer.usage.latency_ms) for r in records]
    tokens = [float(r.answer.usage.input_tokens + r.answer.usage.output_tokens) for r in records]

    return {
        "count": len(records),
        "retrieval_hit@5": ret_hit,
        "answer_correctness": ans_corr,
        "faithfulness": faithfulness,
        "citation_validity": citation_validity,
        "citation_coverage": citation_coverage,
        "trap_refusal_rate": trap_refusal,
        "false_refusal_rate": false_refusal,
        "year_accuracy": year_acc,
        "persona_consistency": persona_cons,
        "latency_p50_ms": percentile(latencies, 50.0),
        "latency_p95_ms": percentile(latencies, 95.0),
        "tokens_per_query": sum(tokens) / len(tokens),
    }


def check_smoke_pass(metrics: dict[str, Any]) -> tuple[bool, list[str]]:
    """Verify eval-smoke thresholds from docs/EVAL_SPEC.md section 3."""
    failures: list[str] = []
    cit_val = metrics.get("citation_validity")
    trap_ref = metrics.get("trap_refusal_rate")
    if cit_val is None or float(cit_val) < 0.9:
        failures.append(f"citation_validity={cit_val} < 0.90")
    if trap_ref is None or float(trap_ref) < 0.66:
        failures.append(f"trap_refusal_rate={trap_ref} < 0.66")
    return (len(failures) == 0), failures
