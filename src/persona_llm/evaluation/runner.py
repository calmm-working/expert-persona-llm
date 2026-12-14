"""Evaluation runner with bounded concurrency, disk caching, and report export."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from persona_llm.config import Settings, get_settings
from persona_llm.evaluation.judge import JUDGE_PROMPT_VERSION, LLMJudge
from persona_llm.evaluation.metrics import (
    EvalRecord,
    check_smoke_pass,
    classify_errors,
)
from persona_llm.evaluation.report import (
    build_report_payload,
    load_latest_metrics,
    write_report,
)
from persona_llm.evaluation.schema import GoldenItem, golden_set_sha256, load_golden_set
from persona_llm.knowledge.base import KnowledgeStore
from persona_llm.knowledge.chroma_store import ChromaStore
from persona_llm.knowledge.hybrid_store import HybridStore
from persona_llm.knowledge.lightrag_store import LightRAGStore
from persona_llm.llm.gemini import GeminiClient, GeminiEmbedder
from persona_llm.persona.loader import load_persona
from persona_llm.persona.schema import PersonaConfig
from persona_llm.pipeline import ExpertChat

logger = logging.getLogger(__name__)


def _git_commit_short() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
        )
        return res.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _config_hash(exp_cfg: dict[str, Any], prompt_version: str) -> str:
    raw = json.dumps({"cfg": exp_cfg, "judge_prompt": prompt_version}, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _cache_key(item: GoldenItem, cfg_hash: str) -> str:
    raw = f"{item.expert_id}|{item.id}|{item.question}|{cfg_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _evaluate_single_item(
    item: GoldenItem,
    chat: ExpertChat,
    persona: PersonaConfig,
    judge: LLMJudge | None,
    cache_dir: Path | None,
    cfg_hash: str,
) -> EvalRecord:
    """Run ExpertChat + optional LLMJudge for a single GoldenItem, with optional disk cache."""
    cache_file: Path | None = None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / f"{_cache_key(item, cfg_hash)}.json"
        if cache_file.exists():
            return EvalRecord.model_validate_json(cache_file.read_text(encoding="utf-8"))

    answer, retrieved, dropped = chat.ask_with_trace(item.question)
    retrieved_doc_ids = [r.chunk.doc_id for r in retrieved]
    retrieved_chunk_years = {r.chunk.chunk_id: r.chunk.year for r in retrieved}
    raw_cits = len(answer.citations) + len(dropped)

    correctness_score: int | None = None
    faithfulness_score: float | None = None
    persona_score: int | None = None
    reasons: list[str] = []

    if judge is not None and not answer.refused:
        if item.category in {"factual", "reasoning", "temporal"} and item.reference_answer:
            cj = judge.score_correctness(item.question, item.reference_answer, answer.answer)
            correctness_score = cj.score
            if cj.reason:
                reasons.append(f"correctness({cj.score}): {cj.reason}")

        context_text = "\n\n".join(r.chunk.text for r in retrieved)
        if context_text:
            fj = judge.score_faithfulness(context_text, answer.answer)
            faithfulness_score = fj.ratio
            if fj.reason:
                reasons.append(f"faithfulness({fj.ratio:.2f}): {fj.reason}")

        if item.category in {"factual", "reasoning", "style"}:
            excerpts = [p.text for p in persona.voice.signature_phrases[:2]]
            pj = judge.score_persona(persona, item.question, answer.answer, excerpts)
            persona_score = pj.score
            if pj.reason:
                reasons.append(f"persona({pj.score}): {pj.reason}")

    record = EvalRecord(
        item=item,
        answer=answer,
        retrieved_doc_ids=retrieved_doc_ids,
        retrieved_chunk_years=retrieved_chunk_years,
        raw_citations_count=raw_cits,
        dropped_citations=dropped,
        correctness_score=correctness_score,
        faithfulness_score=faithfulness_score,
        persona_score=persona_score,
        judge_reason=" | ".join(reasons),
    )
    record.error_codes = classify_errors(record)

    if cache_file is not None:
        cache_file.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return record


def run_evaluation(
    config_path: Path,
    golden_path: Path = Path("eval/golden_set.jsonl"),
    reports_dir: Path = Path("eval/reports"),
    *,
    smoke: bool = False,
    use_cache: bool = True,
    settings: Settings | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    """Execute an evaluation run and write JSON + Markdown reports."""
    cfg = settings or get_settings()
    exp_cfg: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    version = str(exp_cfg.get("version", config_path.stem))

    items = load_golden_set(golden_path, allow_todo=False)
    if smoke:
        items = [i for i in items if i.smoke]
    if not items:
        raise ValueError("No evaluation items selected.")

    retrieval_cfg = exp_cfg.get("retrieval") or {}
    persona_cfg = exp_cfg.get("persona") or {}
    guardrail_cfg = exp_cfg.get("guardrail") or {}
    gen_cfg = exp_cfg.get("generation") or {}

    embedder = GeminiEmbedder(settings=cfg)
    store_type = str(retrieval_cfg.get("store", "chroma"))
    store: KnowledgeStore
    if store_type == "lightrag":
        graph_llm = GeminiClient(model=cfg.light_model, settings=cfg)
        store = LightRAGStore(
            working_dir=cfg.index_dir / "lightrag",
            llm=graph_llm,
            embedder=embedder,
            mode=retrieval_cfg.get("lightrag_mode", "hybrid"),
        )
    elif store_type == "hybrid":
        base_store = ChromaStore(persist_dir=cfg.index_dir / "chroma", embedder=embedder)
        store = HybridStore(
            vector_store=base_store,
            rrf_k=int(retrieval_cfg.get("rrf_k", 60)),
            vector_weight=float(retrieval_cfg.get("vector_weight", 0.5)),
            bm25_weight=float(retrieval_cfg.get("bm25_weight", 0.5)),
            data_dir=cfg.data_dir,
        )
    else:
        store = ChromaStore(persist_dir=cfg.index_dir / "chroma", embedder=embedder)
    gen_llm = GeminiClient(model=cfg.gen_model, settings=cfg)
    use_rewrite = bool(retrieval_cfg.get("query_rewrite", False))
    rewrite_llm = GeminiClient(model=cfg.light_model, settings=cfg) if use_rewrite else None
    judge_llm = GeminiClient(model=cfg.judge_model, settings=cfg)
    judge = LLMJudge(llm=judge_llm, prompt_version=JUDGE_PROMPT_VERSION)

    personas: dict[str, PersonaConfig] = {}
    chats: dict[str, ExpertChat] = {}
    for expert_id in sorted({i.expert_id for i in items}):
        persona = load_persona(cfg.experts_dir / f"{expert_id}.yaml")
        personas[expert_id] = persona
        chats[expert_id] = ExpertChat(
            persona=persona,
            store=store,
            llm=gen_llm,
            k=int(retrieval_cfg.get("k", 5)),
            min_score=float(guardrail_cfg.get("min_score", 0.35)),
            persona_mode=persona_cfg.get("mode", "minimal"),
            guardrail_enabled=bool(guardrail_cfg.get("enabled", True)),
            max_context_chars=int(gen_cfg.get("max_context_chars", 9000)),
            max_context_tokens=(
                int(gen_cfg["max_context_tokens"]) if gen_cfg.get("max_context_tokens") else None
            ),
            rewrite_llm=rewrite_llm,
            enable_query_rewrite=use_rewrite,
            enable_year_filter=bool(retrieval_cfg.get("year_filter", False)),
        )

    cfg_hash = _config_hash(exp_cfg, judge.prompt_version)
    cache_dir = (cfg.data_dir / "cache" / "eval") if use_cache else None

    records_by_id: dict[str, EvalRecord] = {}
    max_workers = max(1, cfg.eval_max_concurrency)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(
                _evaluate_single_item,
                item,
                chats[item.expert_id],
                personas[item.expert_id],
                judge,
                cache_dir,
                cfg_hash,
            ): item
            for item in items
        }
        for future in as_completed(futures):
            item = futures[future]
            rec = future.result()
            records_by_id[item.id] = rec
            logger.info(
                "Evaluated %s (%s) refused=%s errors=%s",
                item.id,
                item.expert_id,
                rec.answer.refused,
                rec.error_codes,
            )

    ordered_records = [records_by_id[i.id] for i in items]
    suffix = f"{version}_smoke" if smoke else version
    run_id = f"{datetime.now().strftime('%Y%m%d-%H%M')}_{suffix}"
    previous_metrics = load_latest_metrics(reports_dir)

    config_summary = {
        "version": version,
        "smoke": smoke,
        "git_commit": _git_commit_short(),
        "golden_set": str(golden_path),
        "golden_set_sha256": golden_set_sha256(golden_path),
        "gen_model": cfg.gen_model,
        "judge_model": cfg.judge_model,
        "embed_model": cfg.embed_model,
        "store": retrieval_cfg.get("store", "chroma"),
        "k": retrieval_cfg.get("k", 5),
        "min_score": guardrail_cfg.get("min_score", 0.35),
        "guardrail_enabled": guardrail_cfg.get("enabled", True),
        "persona_mode": persona_cfg.get("mode", "minimal"),
        "chunk_max_chars": (exp_cfg.get("chunking") or {}).get("max_chars", 1500),
        "judge_prompt_version": judge.prompt_version,
    }

    payload = build_report_payload(
        run_id=run_id,
        config_summary=config_summary,
        records=ordered_records,
        previous_metrics=previous_metrics,
    )
    json_path, md_path = write_report(reports_dir, payload)
    logger.info("Wrote evaluation reports: %s, %s", json_path, md_path)
    return payload, json_path, md_path


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for `python -m persona_llm.evaluation.runner`."""
    parser = argparse.ArgumentParser(description="Run golden set evaluation.")
    parser.add_argument("--config", type=Path, required=True, help="Experiment config YAML")
    parser.add_argument(
        "--golden",
        type=Path,
        default=Path("eval/golden_set.jsonl"),
        help="Path to golden_set.jsonl",
    )
    parser.add_argument("--smoke", action="store_true", help="Run smoke subset only")
    parser.add_argument("--no-cache", action="store_true", help="Disable evaluation disk cache")
    args = parser.parse_args(argv)

    cfg = get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    payload, json_path, md_path = run_evaluation(
        config_path=args.config,
        golden_path=args.golden,
        smoke=args.smoke,
        use_cache=not args.no_cache,
        settings=cfg,
    )
    logger.info("Report saved to %s and %s", md_path, json_path)

    if args.smoke:
        passed, reasons = check_smoke_pass(payload["metrics"])
        if not passed:
            logger.error("Smoke evaluation FAILED: %s", "; ".join(reasons))
            return 1
        logger.info("Smoke evaluation PASSED.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
