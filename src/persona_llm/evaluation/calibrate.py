"""Judge calibration script verifying >= 80% agreement with human labels."""

from __future__ import annotations

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path

from persona_llm.config import Settings, get_settings
from persona_llm.evaluation.judge import JUDGE_PROMPT_VERSION, LLMJudge
from persona_llm.evaluation.schema import CalibrationItem, load_calibration_set
from persona_llm.llm.gemini import GeminiClient
from persona_llm.persona.loader import load_persona

logger = logging.getLogger(__name__)

MIN_CALIBRATION_SAMPLES = 15
MIN_AGREEMENT_RATE = 0.80


@dataclass(frozen=True)
class CalibrationResult:
    """Agreement statistics between LLMJudge and human annotations."""

    total_items: int
    total_checks: int
    agreed_checks: int
    agreement_rate: float
    passed: bool


def evaluate_calibration(
    items: list[CalibrationItem],
    judge: LLMJudge,
    experts_dir: Path = Path("experts"),
    *,
    min_samples: int = MIN_CALIBRATION_SAMPLES,
    min_agreement: float = MIN_AGREEMENT_RATE,
) -> CalibrationResult:
    """Compare LLMJudge scores against human labels (within <=1 point on 1..5 scale)."""
    if len(items) < min_samples:
        raise ValueError(
            f"Need at least {min_samples} labeled samples in judge_calibration.jsonl "
            f"(found {len(items)})."
        )

    total_checks = 0
    agreed_checks = 0

    for item in items:
        if item.human_correctness is not None and item.reference_answer:
            cj = judge.score_correctness(item.question, item.reference_answer, item.answer)
            total_checks += 1
            if abs(cj.score - item.human_correctness) <= 1:
                agreed_checks += 1

        if item.human_faithful is not None and item.context_text:
            fj = judge.score_faithfulness(item.context_text, item.answer)
            judge_faithful = fj.ratio >= 0.8
            total_checks += 1
            if judge_faithful == item.human_faithful:
                agreed_checks += 1

        if item.human_persona is not None and item.expert_id:
            persona = load_persona(experts_dir / f"{item.expert_id}.yaml")
            pj = judge.score_persona(persona, item.question, item.answer)
            total_checks += 1
            if abs(pj.score - item.human_persona) <= 1:
                agreed_checks += 1

    agreement_rate = (agreed_checks / total_checks) if total_checks > 0 else 0.0
    passed = total_checks > 0 and agreement_rate >= min_agreement
    return CalibrationResult(
        total_items=len(items),
        total_checks=total_checks,
        agreed_checks=agreed_checks,
        agreement_rate=agreement_rate,
        passed=passed,
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python -m persona_llm.evaluation.calibrate`."""
    parser = argparse.ArgumentParser(description="Calibrate LLM judge against human labels.")
    parser.add_argument(
        "--calibration",
        type=Path,
        default=Path("eval/judge_calibration.jsonl"),
        help="Path to judge_calibration.jsonl",
    )
    args = parser.parse_args(argv)

    cfg: Settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    items = load_calibration_set(args.calibration)
    judge = LLMJudge(
        llm=GeminiClient(model=cfg.judge_model, settings=cfg),
        prompt_version=JUDGE_PROMPT_VERSION,
    )
    result = evaluate_calibration(items, judge, experts_dir=cfg.experts_dir)
    logger.info(
        "Calibration result: items=%d agreed=%d/%d (%.1f%%) passed=%s",
        result.total_items,
        result.agreed_checks,
        result.total_checks,
        result.agreement_rate * 100.0,
        result.passed,
    )
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
