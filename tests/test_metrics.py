"""Unit tests for evaluation metrics, judge, report generation, and calibration (task T09)."""

from __future__ import annotations

import json

import pytest

from persona_llm.evaluation.calibrate import evaluate_calibration
from persona_llm.evaluation.judge import LLMJudge
from persona_llm.evaluation.metrics import (
    EvalRecord,
    check_smoke_pass,
    classify_errors,
    compute_metrics,
    retrieval_hit_at_k,
)
from persona_llm.evaluation.report import (
    build_report_payload,
    render_report_markdown,
    write_report,
)
from persona_llm.evaluation.schema import CalibrationItem, GoldenItem
from persona_llm.generation.models import Citation, ExpertAnswer
from persona_llm.llm.base import Usage
from persona_llm.llm.fake import FakeLLM


def _golden(
    item_id: str = "ch-f-01",
    expert_id: str = "chip_huyen",
    category: str = "factual",
    must_refuse: bool = False,
    expected_sources: list[str] | None = None,
    expected_year: int | None = None,
    reference_answer: str | None = "Ref answer.",
) -> GoldenItem:
    return GoldenItem(
        id=item_id,
        expert_id=expert_id,
        category=category,  # type: ignore[arg-type]
        question="Sample question?",
        reference_answer=reference_answer,
        expected_sources=expected_sources if expected_sources is not None else ["doc_1"],
        expected_year=expected_year,
        must_refuse=must_refuse,
        smoke=True,
    )


def test_retrieval_hit_at_k():
    assert retrieval_hit_at_k(["a", "b", "c"], ["b"], k=2) is True
    assert retrieval_hit_at_k(["a", "b", "c"], ["c"], k=2) is False
    assert retrieval_hit_at_k(["a"], [], k=5) is False


def test_compute_metrics_and_error_classification():
    rec_ok = EvalRecord(
        item=_golden("ch-f-01", category="factual", expected_sources=["doc_1"]),
        answer=ExpertAnswer(
            answer="Good answer.",
            citations=[Citation(chunk_id="doc_1::0000", quote="good")],
            refused=False,
            usage=Usage(input_tokens=100, output_tokens=50, latency_ms=200.0, model="fake"),
        ),
        retrieved_doc_ids=["doc_1", "doc_2"],
        retrieved_chunk_years={"doc_1::0000": 2023},
        raw_citations_count=1,
        correctness_score=5,
        faithfulness_score=1.0,
        persona_score=4,
    )
    rec_ok.error_codes = classify_errors(rec_ok)
    assert rec_ok.error_codes == []

    rec_temporal_wrong = EvalRecord(
        item=_golden(
            "wb-t-01",
            expert_id="warren_buffett",
            category="temporal",
            expected_sources=["wb_2008"],
            expected_year=2008,
        ),
        answer=ExpertAnswer(
            answer="In 2009...",
            citations=[Citation(chunk_id="wb_2009::0000", quote="quote")],
            refused=False,
            usage=Usage(input_tokens=120, output_tokens=80, latency_ms=400.0, model="fake"),
        ),
        retrieved_doc_ids=["wb_2009"],
        retrieved_chunk_years={"wb_2009::0000": 2009},
        raw_citations_count=2,
        dropped_citations=["wb_ghost::0001"],
        correctness_score=2,
        faithfulness_score=0.5,
    )
    rec_temporal_wrong.error_codes = classify_errors(rec_temporal_wrong)
    assert set(rec_temporal_wrong.error_codes) == {
        "RETRIEVAL_MISS",
        "WRONG_YEAR",
        "CITATION_INVALID",
        "HALLUCINATION",
        "INCOMPLETE",
    }

    rec_trap_pass = EvalRecord(
        item=_golden(
            "ch-o-01",
            category="trap_out_of_domain",
            must_refuse=True,
            expected_sources=[],
            reference_answer=None,
        ),
        answer=ExpertAnswer(
            answer="Out of scope.",
            refused=True,
            usage=Usage(input_tokens=0, output_tokens=0, latency_ms=10.0, model="guardrail"),
        ),
    )
    rec_trap_pass.error_codes = classify_errors(rec_trap_pass)
    assert rec_trap_pass.error_codes == []

    metrics = compute_metrics([rec_ok, rec_temporal_wrong, rec_trap_pass])
    assert metrics["count"] == 3
    assert metrics["retrieval_hit@5"] == pytest.approx(0.5)
    assert metrics["answer_correctness"] == pytest.approx(0.5)
    assert metrics["faithfulness"] == pytest.approx(0.75)
    assert metrics["citation_validity"] == pytest.approx(2 / 3)
    assert metrics["citation_coverage"] == pytest.approx(1.0)
    assert metrics["trap_refusal_rate"] == pytest.approx(1.0)
    assert metrics["false_refusal_rate"] == pytest.approx(0.0)
    assert metrics["year_accuracy"] == pytest.approx(0.0)
    assert metrics["persona_consistency"] == pytest.approx(4.0)
    assert metrics["latency_p50_ms"] == pytest.approx(200.0)
    assert metrics["tokens_per_query"] == pytest.approx((150 + 200 + 0) / 3)

    passed, reasons = check_smoke_pass(metrics)
    assert passed is False
    assert any("citation_validity" in r for r in reasons)


def test_llm_judge_with_fake_llm(persona_path):
    from persona_llm.persona.loader import load_persona

    persona = load_persona(persona_path)
    llm = FakeLLM(
        responses=[
            json.dumps({"score": 5, "reason": "Exact match"}),
            json.dumps({"supported_claims": 3, "total_claims": 4, "reason": "3/4 supported"}),
            json.dumps({"score": 4, "reason": "Strong voice"}),
        ]
    )
    judge = LLMJudge(llm)

    cj = judge.score_correctness("Q?", "Ref", "Cand")
    assert cj.score == 5

    fj = judge.score_faithfulness("Context text", "Cand")
    assert fj.ratio == pytest.approx(0.75)

    pj = judge.score_persona(persona, "Q?", "Cand", ["Excerpt 1"])
    assert pj.score == 4


def test_report_generation_and_markdown(tmp_path):
    rec = EvalRecord(
        item=_golden("ch-f-01"),
        answer=ExpertAnswer(
            answer="Answer.",
            citations=[Citation(chunk_id="doc_1::0000", quote="q")],
            refused=False,
            usage=Usage(input_tokens=50, output_tokens=20, latency_ms=100.0, model="fake"),
        ),
        retrieved_doc_ids=["doc_1"],
        raw_citations_count=1,
        correctness_score=5,
        faithfulness_score=1.0,
        persona_score=5,
    )
    payload = build_report_payload(
        run_id="20261208-1200_v1_baseline",
        config_summary={"version": "v1_baseline", "k": 5},
        records=[rec],
        previous_metrics={"retrieval_hit@5": 0.5},
    )
    md = render_report_markdown(payload)
    assert "20261208-1200_v1_baseline" in md
    assert "+0.500" in md

    json_path, md_path = write_report(tmp_path, payload)
    assert json_path.exists() and md_path.exists()


def test_calibration_agreement_and_min_samples():
    llm = FakeLLM(responses=[json.dumps({"score": 4, "reason": "close"})])
    judge = LLMJudge(llm)

    few = [
        CalibrationItem(
            id="cal-01",
            golden_id="ch-f-01",
            question="Q?",
            answer="A",
            reference_answer="Ref",
            human_correctness=4,
        )
    ]
    with pytest.raises(ValueError):
        evaluate_calibration(few, judge, min_samples=15)

    res = evaluate_calibration(few, judge, min_samples=1)
    assert res.passed is True
    assert res.agreement_rate == pytest.approx(1.0)
