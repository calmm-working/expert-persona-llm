"""Main ExpertChat orchestration pipeline and CLI demo entry point."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import yaml

from persona_llm.config import get_settings
from persona_llm.generation.answerer import generate_answer
from persona_llm.generation.guardrails import filter_valid_citations, should_refuse
from persona_llm.generation.models import ChatTurn, ExpertAnswer
from persona_llm.generation.prompt_builder import PersonaMode, build_system_prompt
from persona_llm.generation.query_rewrite import extract_year_fallback, rewrite_query
from persona_llm.knowledge.base import KnowledgeStore, RetrievedChunk
from persona_llm.knowledge.chroma_store import ChromaStore
from persona_llm.knowledge.hybrid_store import HybridStore
from persona_llm.knowledge.lightrag_store import LightRAGStore
from persona_llm.llm.base import LLMClient, Usage
from persona_llm.llm.gemini import GeminiClient, GeminiEmbedder
from persona_llm.persona.loader import load_persona
from persona_llm.persona.schema import PersonaConfig

logger = logging.getLogger(__name__)


class ExpertChat:
    """Orchestrates retrieval, guardrails, persona prompting, generation, and citation checks."""

    def __init__(
        self,
        persona: PersonaConfig,
        store: KnowledgeStore,
        llm: LLMClient,
        k: int = 5,
        min_score: float = 0.35,
        *,
        persona_mode: PersonaMode = "minimal",
        guardrail_enabled: bool = True,
        max_context_chars: int = 9000,
        max_context_tokens: int | None = None,
        rewrite_llm: LLMClient | None = None,
        enable_query_rewrite: bool = False,
        enable_year_filter: bool = False,
    ) -> None:
        self.persona = persona
        self.store = store
        self.llm = llm
        self.k = k
        self.min_score = min_score
        self.persona_mode: PersonaMode = persona_mode
        self.guardrail_enabled = guardrail_enabled
        self.max_context_chars = max_context_chars
        self.max_context_tokens = max_context_tokens
        self.rewrite_llm = rewrite_llm
        self.enable_query_rewrite = enable_query_rewrite
        self.enable_year_filter = enable_year_filter
        # Pre-render static persona system prompt once so Gemini implicit caching hits reliably.
        self._system_prompt = build_system_prompt(persona, mode=persona_mode)

    @staticmethod
    def _contextualize_retrieval_query(question: str, history: Sequence[ChatTurn] | None) -> str:
        """Augment short follow-up questions with the last user turn for better retrieval."""
        if not history or len(question.split()) >= 12:
            return question
        for turn in reversed(history):
            if turn.role == "user" and turn.content.strip():
                return f"{turn.content.strip()} {question}"
        return question

    def ask_with_trace(
        self,
        question: str,
        year: int | None = None,
        history: Sequence[ChatTurn] | None = None,
    ) -> tuple[ExpertAnswer, list[RetrievedChunk], list[str]]:
        """Run the full pipeline and also return retrieved chunks and dropped citation IDs."""
        search_query = self._contextualize_retrieval_query(question, history)
        effective_year = year
        rewrite_usage = Usage()

        if self.enable_query_rewrite and self.rewrite_llm is not None:
            rewritten, rewrite_usage = rewrite_query(search_query, self.persona, self.rewrite_llm)
            search_query = rewritten.search_query
            if effective_year is None and self.enable_year_filter:
                effective_year = rewritten.year
        elif self.enable_year_filter and effective_year is None:
            effective_year = extract_year_fallback(search_query)

        retrieved = self.store.search(
            search_query,
            expert_id=self.persona.expert_id,
            k=self.k,
            year=effective_year,
        )

        if self.guardrail_enabled and should_refuse(retrieved, self.min_score):
            logger.info(
                "Guardrail refused question for expert=%s (retrieved=%d, min_score=%.2f)",
                self.persona.expert_id,
                len(retrieved),
                self.min_score,
            )
            refusal = ExpertAnswer(
                answer=self.persona.refusal_message,
                citations=[],
                refused=True,
                refusal_reason="insufficient_context",
                usage=Usage(
                    input_tokens=rewrite_usage.input_tokens,
                    output_tokens=rewrite_usage.output_tokens,
                    cached_tokens=rewrite_usage.cached_tokens,
                    latency_ms=rewrite_usage.latency_ms,
                    model="guardrail",
                ),
            )
            return refusal, retrieved, []

        raw_answer = generate_answer(
            persona=self.persona,
            question=question,
            retrieved=retrieved,
            llm=self.llm,
            persona_mode=self.persona_mode,
            max_context_chars=self.max_context_chars,
            max_context_tokens=self.max_context_tokens,
            system_prompt=self._system_prompt,
            history=history,
        )

        valid_citations, dropped_ids = filter_valid_citations(raw_answer.citations, retrieved)
        if dropped_ids:
            logger.warning(
                "Dropped %d invalid citation(s) for expert=%s: %s",
                len(dropped_ids),
                self.persona.expert_id,
                dropped_ids,
            )

        combined_usage = Usage(
            input_tokens=raw_answer.usage.input_tokens + rewrite_usage.input_tokens,
            output_tokens=raw_answer.usage.output_tokens + rewrite_usage.output_tokens,
            cached_tokens=raw_answer.usage.cached_tokens + rewrite_usage.cached_tokens,
            latency_ms=raw_answer.usage.latency_ms + rewrite_usage.latency_ms,
            model=raw_answer.usage.model,
        )
        final_answer = ExpertAnswer(
            answer=raw_answer.answer,
            citations=valid_citations,
            refused=raw_answer.refused,
            refusal_reason=raw_answer.refusal_reason,
            usage=combined_usage,
        )
        return final_answer, retrieved, dropped_ids

    def ask(
        self,
        question: str,
        year: int | None = None,
        history: Sequence[ChatTurn] | None = None,
    ) -> ExpertAnswer:
        """Answer a question as the configured expert using grounded context from the store."""
        answer, _, _ = self.ask_with_trace(question, year=year, history=history)
        return answer


def _load_pipeline_config(config_path: Path | None) -> dict[str, Any]:
    """Load an experiment config YAML, returning an empty dict if omitted."""
    if config_path is None:
        return {}
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    return dict(yaml.safe_load(config_path.read_text(encoding="utf-8")) or {})


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: `python -m persona_llm.pipeline --expert <id> \"<question>\"`."""
    parser = argparse.ArgumentParser(description="Ask a question to an Expert Persona.")
    parser.add_argument("--expert", required=True, help="Expert ID (e.g. my_expert)")
    parser.add_argument("--year", type=int, default=None, help="Optional publication year filter")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/v1_baseline.yaml"),
        help="Path to experiment config YAML",
    )
    parser.add_argument("question", help="Question to ask the expert")
    args = parser.parse_args(argv)

    cfg = get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    exp_cfg = _load_pipeline_config(args.config)
    retrieval_cfg = exp_cfg.get("retrieval") or {}
    persona_cfg = exp_cfg.get("persona") or {}
    guardrail_cfg = exp_cfg.get("guardrail") or {}
    gen_cfg = exp_cfg.get("generation") or {}

    persona_path = cfg.experts_dir / f"{args.expert}.yaml"
    persona = load_persona(persona_path)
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
    llm = GeminiClient(settings=cfg)
    use_rewrite = bool(retrieval_cfg.get("query_rewrite", False))
    rewrite_llm = GeminiClient(model=cfg.light_model, settings=cfg) if use_rewrite else None

    chat = ExpertChat(
        persona=persona,
        store=store,
        llm=llm,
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

    result = chat.ask(args.question, year=args.year)
    out = sys.stdout
    out.write(f"=== {persona.display_name} ({persona.expert_id}) ===\n")
    out.write(f"Question: {args.question}\n")
    out.write(f"Refused: {result.refused}\n")
    out.write(f"Answer:\n{result.answer}\n")
    if result.citations:
        out.write("Citations:\n")
        for cit in result.citations:
            out.write(f'  - [{cit.chunk_id}] "{cit.quote}"\n')
    else:
        out.write("Citations: (none)\n")
    out.write(
        f"Usage: model={result.usage.model} in={result.usage.input_tokens} "
        f"out={result.usage.output_tokens} latency_ms={result.usage.latency_ms:.1f}\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
