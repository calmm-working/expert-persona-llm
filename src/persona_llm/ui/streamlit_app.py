"""Streamlit chat UI for Expert Persona LLM (task T17).

Run with: `uv run streamlit run src/persona_llm/ui/streamlit_app.py` (or `./tasks.ps1 ui`).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import streamlit as st

from persona_llm.config import Settings, get_settings
from persona_llm.generation.models import ChatTurn, Citation
from persona_llm.knowledge.base import KnowledgeStore, RetrievedChunk
from persona_llm.knowledge.chroma_store import ChromaStore
from persona_llm.knowledge.hybrid_store import HybridStore
from persona_llm.llm.base import Usage
from persona_llm.llm.gemini import GeminiClient, GeminiEmbedder
from persona_llm.persona.loader import list_personas
from persona_llm.persona.schema import PersonaConfig
from persona_llm.pipeline import ExpertChat

logger = logging.getLogger(__name__)


def load_available_years(data_dir: Path, expert_id: str) -> list[int]:
    """Return sorted distinct publication years available in processed documents for an expert."""
    docs_path = data_dir / "processed" / expert_id / "documents.jsonl"
    if not docs_path.exists():
        return []
    years: set[int] = set()
    for raw_line in docs_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            year = json.loads(line).get("year")
            if isinstance(year, int):
                years.add(year)
        except json.JSONDecodeError:
            continue
    return sorted(years, reverse=True)


def enrich_citations(
    citations: list[Citation],
    retrieved: list[RetrievedChunk],
) -> list[dict[str, Any]]:
    """Join validated citations with retrieved chunk metadata (title, year, source_url)."""
    by_id = {item.chunk.chunk_id: item.chunk for item in retrieved}
    enriched: list[dict[str, Any]] = []
    for cit in citations:
        chunk = by_id.get(cit.chunk_id)
        enriched.append(
            {
                "chunk_id": cit.chunk_id,
                "quote": cit.quote,
                "doc_id": chunk.doc_id if chunk else cit.chunk_id.split("::")[0],
                "title": chunk.title if chunk else cit.chunk_id,
                "year": chunk.year if chunk else None,
                "source_url": chunk.source_url if chunk else "",
            }
        )
    return enriched


def format_usage_line(usage: Usage, top_score: float | None = None) -> str:
    """Format model name, token counts, latency, and optional top retrieval score."""
    total_tokens = usage.input_tokens + usage.output_tokens
    parts = [
        f"Model: `{usage.model or 'unknown'}`",
        f"Latency: `{usage.latency_ms:.0f} ms`",
        f"Tokens: `{total_tokens}` (in `{usage.input_tokens}` / out `{usage.output_tokens}`)",
    ]
    if top_score is not None:
        parts.append(f"Top retrieval score: `{top_score:.2f}`")
    return " · ".join(parts)


def suggest_sample_questions(persona: PersonaConfig, limit: int = 3) -> list[str]:
    """Build config-driven sample questions from persona few-shots and in-scope topics."""
    suggestions: list[str] = [shot.question for shot in persona.few_shots[:limit]]
    for topic in persona.in_scope_topics:
        if len(suggestions) >= limit:
            break
        suggestions.append(f"What are your core principles on {topic}?")
    return suggestions[:limit]


@st.cache_resource
def _get_shared_backends() -> tuple[Settings, KnowledgeStore, GeminiClient]:
    """Initialize and cache Settings, HybridStore (V3-opt), and GeminiClient across reruns."""
    cfg = get_settings()
    embedder = GeminiEmbedder(settings=cfg)
    chroma = ChromaStore(persist_dir=cfg.index_dir / "chroma", embedder=embedder)
    store = HybridStore(
        vector_store=chroma,
        rrf_k=60,
        vector_weight=0.5,
        bm25_weight=0.5,
        data_dir=cfg.data_dir,
    )
    llm = GeminiClient(settings=cfg)
    return cfg, store, llm


def _render_citations(citations: list[dict[str, Any]]) -> None:
    """Render an expandable citation list with doc title, year, verbatim quote, and link."""
    if not citations:
        st.caption("Citations: none")
        return
    with st.expander(f"Citations ({len(citations)})", expanded=True):
        for idx, cit in enumerate(citations, start=1):
            year_txt = str(cit["year"]) if cit.get("year") is not None else "n/a"
            title = cit.get("title") or cit["doc_id"]
            url = cit.get("source_url") or ""
            header = (
                f"**{idx}. [{title}]({url})** ({year_txt})"
                if url
                else f"**{idx}. {title}** ({year_txt})"
            )
            st.markdown(f"{header} — `{cit['chunk_id']}`")
            st.markdown(f'> "{cit["quote"]}"')


def render_app() -> None:
    """Render the Expert Persona LLM Streamlit interface."""
    st.set_page_config(page_title="Expert Persona LLM", layout="wide")
    st.title("Expert Persona LLM")
    st.caption("Grounded expert simulation with verbatim citations and retrieval guardrails.")

    cfg = get_settings()
    personas: list[PersonaConfig] = list_personas(cfg.experts_dir)
    if not personas:
        st.error(f"No expert YAML personas found in `{cfg.experts_dir}`.")
        return

    personas_by_id = {p.expert_id: p for p in personas}
    expert_ids = list(personas_by_id.keys())

    with st.sidebar:
        st.header("Configuration")
        selected_id = st.selectbox(
            "Expert",
            options=expert_ids,
            format_func=lambda eid: f"{personas_by_id[eid].display_name} ({eid})",
        )
        persona = personas_by_id[selected_id]
        st.markdown(f"**Domain**: {persona.domain_description}")
        if persona.in_scope_topics:
            st.caption("Topics: " + ", ".join(persona.in_scope_topics[:6]))

        years = load_available_years(cfg.data_dir, selected_id)
        year_options: list[int | None] = [None, *years]
        selected_year = st.selectbox(
            "Year filter (optional)",
            options=year_options,
            format_func=lambda y: "All years" if y is None else str(y),
        )

        persona_mode = st.radio("Persona prompt mode", options=["full", "minimal"], index=0)
        k_chunks = st.slider("Top-k retrieved chunks", min_value=1, max_value=10, value=5)
        auto_year_filter = st.checkbox("Auto-detect year from question", value=True)
        guardrail_enabled = st.checkbox("Enable retrieval guardrail", value=True)
        min_score = st.slider(
            "Guardrail min_score",
            min_value=0.0,
            max_value=1.0,
            value=0.60,
            step=0.05,
            disabled=not guardrail_enabled,
        )
        st.caption("Backend: Hybrid BM25 + Vector (V3-opt) · Multi-turn Q&A (last 6 turns)")

        if st.button("Clear conversation", use_container_width=True):
            st.session_state["messages"] = []
            st.rerun()

    if st.session_state.get("active_expert_id") != selected_id:
        st.session_state["active_expert_id"] = selected_id
        st.session_state["messages"] = []

    if "messages" not in st.session_state:
        st.session_state["messages"] = []

    if not st.session_state["messages"]:
        samples = suggest_sample_questions(persona)
        if samples:
            st.markdown("**Try asking:**")
            cols = st.columns(len(samples))
            for idx, (col, sample_q) in enumerate(zip(cols, samples, strict=True)):
                if col.button(
                    sample_q, key=f"sample_{selected_id}_{idx}", use_container_width=True
                ):
                    st.session_state["pending_question"] = sample_q
                    st.rerun()

    for msg in st.session_state["messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant":
                if msg.get("refused"):
                    topics_hint = ", ".join(persona.in_scope_topics[:4])
                    hint = f" Try asking about: {topics_hint}." if topics_hint else ""
                    st.warning(f"Refused: insufficient grounded context or false premise.{hint}")
                _render_citations(msg.get("citations") or [])
                if msg.get("usage_line"):
                    st.caption(msg["usage_line"])

    typed_question = st.chat_input(f"Ask {persona.display_name} a question (English)...")
    question = typed_question or st.session_state.pop("pending_question", None)
    if not question:
        return

    prior_history = [
        ChatTurn(role=msg["role"], content=msg["content"])
        for msg in st.session_state["messages"][-6:]
        if msg.get("role") in {"user", "assistant"} and str(msg.get("content", "")).strip()
    ]

    st.session_state["messages"].append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner(f"Consulting {persona.display_name}'s writings..."):
            try:
                _, store, llm = _get_shared_backends()
                chat = ExpertChat(
                    persona=persona,
                    store=store,
                    llm=llm,
                    k=k_chunks,
                    min_score=min_score,
                    persona_mode=persona_mode,  # type: ignore[arg-type]
                    guardrail_enabled=guardrail_enabled,
                    max_context_chars=4800,
                    max_context_tokens=1200,
                    enable_year_filter=auto_year_filter,
                    enable_query_rewrite=False,
                )
                answer, retrieved, _ = chat.ask_with_trace(
                    question, year=selected_year, history=prior_history or None
                )
            except Exception as exc:
                logger.exception("Error while answering question in Streamlit UI")
                st.error(f"Failed to generate answer: {exc}")
                return

        st.markdown(answer.answer)
        if answer.refused:
            topics_hint = ", ".join(persona.in_scope_topics[:4])
            hint = f" Try asking about: {topics_hint}." if topics_hint else ""
            st.warning(f"Refused: insufficient grounded context or false premise.{hint}")

        enriched_cits = enrich_citations(answer.citations, retrieved)
        _render_citations(enriched_cits)

        top_score = max((item.score for item in retrieved), default=0.0)
        usage_line = format_usage_line(answer.usage, top_score=top_score)
        st.caption(usage_line)

        st.session_state["messages"].append(
            {
                "role": "assistant",
                "content": answer.answer,
                "refused": answer.refused,
                "citations": enriched_cits,
                "usage_line": usage_line,
            }
        )


if __name__ == "__main__":
    render_app()
