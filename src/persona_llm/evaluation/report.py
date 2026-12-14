"""JSON and Markdown report generator for evaluation runs per docs/EVAL_SPEC.md section 5."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from persona_llm.evaluation.metrics import EvalRecord, compute_metrics

_METRIC_KEYS: list[str] = [
    "retrieval_hit@5",
    "answer_correctness",
    "faithfulness",
    "citation_validity",
    "citation_coverage",
    "trap_refusal_rate",
    "false_refusal_rate",
    "year_accuracy",
    "persona_consistency",
    "latency_p50_ms",
    "latency_p95_ms",
    "tokens_per_query",
]


def _fmt_metric(key: str, value: Any) -> str:
    if value is None:
        return "—"
    if key in {"latency_p50_ms", "latency_p95_ms", "tokens_per_query"}:
        return f"{float(value):.1f}"
    if key == "persona_consistency":
        return f"{float(value):.2f} / 5"
    return f"{float(value):.3f}"


def _fmt_delta(key: str, current: Any, previous: Any) -> str:
    if current is None or previous is None:
        return "—"
    diff = float(current) - float(previous)
    sign = "+" if diff >= 0 else ""
    if key in {"latency_p50_ms", "latency_p95_ms", "tokens_per_query"}:
        return f"{sign}{diff:.1f}"
    return f"{sign}{diff:.3f}"


def build_report_payload(
    run_id: str,
    config_summary: dict[str, Any],
    records: list[EvalRecord],
    previous_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the structured JSON report payload for an evaluation run."""
    overall = compute_metrics(records)

    by_expert_groups: dict[str, list[EvalRecord]] = defaultdict(list)
    by_category_groups: dict[str, list[EvalRecord]] = defaultdict(list)
    for rec in records:
        by_expert_groups[rec.item.expert_id].append(rec)
        by_category_groups[rec.item.category].append(rec)

    by_expert = {exp: compute_metrics(recs) for exp, recs in sorted(by_expert_groups.items())}
    by_category = {cat: compute_metrics(recs) for cat, recs in sorted(by_category_groups.items())}

    failed = [
        {
            "id": r.item.id,
            "expert_id": r.item.expert_id,
            "category": r.item.category,
            "question": r.item.question,
            "answer": r.answer.answer,
            "refused": r.answer.refused,
            "retrieved_doc_ids": r.retrieved_doc_ids,
            "error_codes": list(r.error_codes),
            "judge_reason": r.judge_reason,
        }
        for r in records
        if r.error_codes
    ]

    top_latency = sorted(records, key=lambda r: r.answer.usage.latency_ms, reverse=True)[:5]
    top_cost = [
        {
            "id": r.item.id,
            "expert_id": r.item.expert_id,
            "latency_ms": round(r.answer.usage.latency_ms, 1),
            "tokens": r.answer.usage.input_tokens + r.answer.usage.output_tokens,
            "question": r.item.question,
        }
        for r in top_latency
    ]

    return {
        "run_id": run_id,
        "config": config_summary,
        "metrics": overall,
        "previous_metrics": previous_metrics,
        "by_expert": by_expert,
        "by_category": by_category,
        "failed_cases": failed,
        "top_5_slowest": top_cost,
        "records": [r.model_dump(mode="json") for r in records],
    }


def render_report_markdown(payload: dict[str, Any]) -> str:
    """Render an evaluation report payload into GitHub-flavored Markdown."""
    lines: list[str] = [f"# Evaluation Report — `{payload['run_id']}`", ""]

    # 1. Config
    lines.append("## 1. Configuration")
    for k, v in payload["config"].items():
        lines.append(f"- **{k}**: `{v}`")
    lines.append("")

    # 2. Overall metrics
    lines.append("## 2. Overall Metrics")
    prev = payload.get("previous_metrics") or {}
    lines.append("| Metric | Value | Δ vs previous |")
    lines.append("|---|---:|---:|")
    overall = payload["metrics"]
    for key in _METRIC_KEYS:
        val_str = _fmt_metric(key, overall.get(key))
        delta_str = _fmt_delta(key, overall.get(key), prev.get(key))
        lines.append(f"| `{key}` | {val_str} | {delta_str} |")
    lines.append("")

    # 2b. By expert
    lines.append("### By Expert")
    lines.append(
        "| Expert | n | hit@5 | correctness | faithfulness | cit_valid | trap_ref | false_ref |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for exp, m in payload["by_expert"].items():
        hit5 = _fmt_metric("retrieval_hit@5", m.get("retrieval_hit@5"))
        lines.append(
            f"| `{exp}` | {m['count']} | {hit5} "
            f"| {_fmt_metric('answer_correctness', m.get('answer_correctness'))} "
            f"| {_fmt_metric('faithfulness', m.get('faithfulness'))} "
            f"| {_fmt_metric('citation_validity', m.get('citation_validity'))} "
            f"| {_fmt_metric('trap_refusal_rate', m.get('trap_refusal_rate'))} "
            f"| {_fmt_metric('false_refusal_rate', m.get('false_refusal_rate'))} |"
        )
    lines.append("")

    # 2c. By category
    lines.append("### By Category")
    lines.append("| Category | n | hit@5 | correctness | cit_valid | refused |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for cat, m in payload["by_category"].items():
        ref_rate = (
            m.get("trap_refusal_rate") if cat.startswith("trap_") else m.get("false_refusal_rate")
        )
        hit5 = _fmt_metric("retrieval_hit@5", m.get("retrieval_hit@5"))
        lines.append(
            f"| `{cat}` | {m['count']} | {hit5} "
            f"| {_fmt_metric('answer_correctness', m.get('answer_correctness'))} "
            f"| {_fmt_metric('citation_validity', m.get('citation_validity'))} "
            f"| {_fmt_metric('trap_refusal_rate', ref_rate)} |"
        )
    lines.append("")

    # 3. Failed cases
    failed = payload["failed_cases"]
    lines.append(f"## 3. Failed Cases ({len(failed)})")
    if not failed:
        lines.append("No failed cases.")
    else:
        for case in failed:
            codes = ", ".join(case["error_codes"])
            docs = ", ".join(case["retrieved_doc_ids"]) or "(none)"
            lines.append(
                f"### `{case['id']}` ({case['expert_id']} · {case['category']}) — [{codes}]"
            )
            lines.append(f"- **Question**: {case['question']}")
            lines.append(f"- **Retrieved docs**: `{docs}`")
            lines.append(f"- **Answer**: {case['answer']}")
            if case["judge_reason"]:
                lines.append(f"- **Judge**: {case['judge_reason']}")
            lines.append("")

    # 4. Top 5 slowest / heaviest
    lines.append("## 4. Top 5 Latency / Token Queries")
    lines.append("| ID | Expert | Latency (ms) | Tokens | Question |")
    lines.append("|---|---|---:|---:|---|")
    for row in payload["top_5_slowest"]:
        lines.append(
            f"| `{row['id']}` | `{row['expert_id']}` | {row['latency_ms']} "
            f"| {row['tokens']} | {row['question']} |"
        )
    lines.append("")

    return "\n".join(lines)


def write_report(
    reports_dir: Path,
    payload: dict[str, Any],
) -> tuple[Path, Path]:
    """Write `<run_id>.json` and `<run_id>.md` into `reports_dir`."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    run_id = str(payload["run_id"])
    json_path = reports_dir / f"{run_id}.json"
    md_path = reports_dir / f"{run_id}.md"

    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_report_markdown(payload), encoding="utf-8")
    return json_path, md_path


def load_latest_metrics(reports_dir: Path) -> dict[str, Any] | None:
    """Return the `metrics` dict from the most recent JSON report in `reports_dir`, if any."""
    if not reports_dir.exists():
        return None
    json_files = sorted(reports_dir.glob("*.json"))
    if not json_files:
        return None
    try:
        data = json.loads(json_files[-1].read_text(encoding="utf-8"))
        return dict(data.get("metrics") or {})
    except Exception:
        return None
