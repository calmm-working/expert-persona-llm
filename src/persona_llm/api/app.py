"""FastAPI application exposing GET /experts, POST /ask, and POST /ask/stream (SSE)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from persona_llm.config import Settings, get_settings
from persona_llm.generation.models import ChatTurn, ExpertAnswer
from persona_llm.knowledge.base import KnowledgeStore
from persona_llm.knowledge.chroma_store import ChromaStore
from persona_llm.knowledge.hybrid_store import HybridStore
from persona_llm.llm.gemini import GeminiClient, GeminiEmbedder
from persona_llm.persona.loader import list_personas
from persona_llm.persona.schema import PersonaConfig
from persona_llm.pipeline import ExpertChat

logger = logging.getLogger(__name__)

ChatFactory = Callable[[PersonaConfig], ExpertChat]


class ExpertSummary(BaseModel):
    """Public metadata returned by `GET /experts`."""

    expert_id: str
    display_name: str
    domain_description: str
    language: str
    status: str
    in_scope_topics: list[str] = Field(default_factory=list)


class AskRequest(BaseModel):
    """Request body for `POST /ask` and `POST /ask/stream`."""

    expert_id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    year: int | None = None
    history: list[ChatTurn] = Field(default_factory=list)


def _default_chat_factory(settings: Settings) -> ChatFactory:
    """Build a lazy factory using the best-performing V3-opt configuration.

    Uses HybridStore (Chroma + BM25 RRF calibrated to peak cosine similarity),
    full persona prompt, guardrail `min_score=0.60`, regex year filter, and
    1,200-token context budget.
    """
    store_holder: dict[str, KnowledgeStore] = {}
    llm_holder: dict[str, GeminiClient] = {}

    def _build(persona: PersonaConfig) -> ExpertChat:
        if "store" not in store_holder:
            embedder = GeminiEmbedder(settings=settings)
            chroma = ChromaStore(
                persist_dir=settings.index_dir / "chroma",
                embedder=embedder,
            )
            store_holder["store"] = HybridStore(
                vector_store=chroma,
                rrf_k=60,
                vector_weight=0.5,
                bm25_weight=0.5,
                data_dir=settings.data_dir,
            )
        if "llm" not in llm_holder:
            llm_holder["llm"] = GeminiClient(settings=settings)
        return ExpertChat(
            persona=persona,
            store=store_holder["store"],
            llm=llm_holder["llm"],
            k=5,
            min_score=0.60,
            persona_mode="full",
            guardrail_enabled=True,
            max_context_chars=4800,
            max_context_tokens=1200,
            enable_year_filter=True,
            enable_query_rewrite=False,
        )

    return _build


def _stream_sse_events(answer: ExpertAnswer, chunk_size: int = 40) -> Iterator[str]:
    """Yield SSE `token` events followed by a final `done` event containing ExpertAnswer JSON."""
    text = answer.answer
    for start in range(0, len(text), chunk_size):
        piece = text[start : start + chunk_size]
        payload = json.dumps({"text": piece}, ensure_ascii=False)
        yield f"event: token\ndata: {payload}\n\n"

    done_payload = answer.model_dump_json()
    yield f"event: done\ndata: {done_payload}\n\n"


def create_app(
    *,
    experts_dir: Path | None = None,
    chat_factory: ChatFactory | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Create and configure the Expert Persona LLM FastAPI application."""
    cfg = settings or get_settings()
    resolved_experts_dir = experts_dir or cfg.experts_dir
    factory = chat_factory or _default_chat_factory(cfg)

    personas_by_id: dict[str, PersonaConfig] = {
        p.expert_id: p for p in list_personas(resolved_experts_dir)
    }
    chat_cache: dict[str, ExpertChat] = {}

    def _get_chat(expert_id: str) -> ExpertChat:
        persona = personas_by_id.get(expert_id)
        if persona is None:
            raise HTTPException(status_code=404, detail=f"Unknown expert_id: '{expert_id}'")
        if expert_id not in chat_cache:
            chat_cache[expert_id] = factory(persona)
        return chat_cache[expert_id]

    api = FastAPI(title="Expert Persona LLM API", version="0.1.0")

    @api.get("/health")
    def health() -> dict[str, str]:
        """Liveness probe endpoint."""
        return {"status": "ok"}

    @api.get("/experts", response_model=list[ExpertSummary])
    def get_experts() -> list[ExpertSummary]:
        """List all configured expert personas."""
        return [
            ExpertSummary(
                expert_id=p.expert_id,
                display_name=p.display_name,
                domain_description=p.domain_description,
                language=p.language,
                status=p.status,
                in_scope_topics=p.in_scope_topics,
            )
            for p in personas_by_id.values()
        ]

    @api.post("/ask", response_model=ExpertAnswer)
    def ask(req: AskRequest) -> ExpertAnswer:
        """Ask an expert a question and return a grounded JSON ExpertAnswer."""
        question = req.question.strip()
        if not question:
            raise HTTPException(status_code=422, detail="question must not be blank")
        chat = _get_chat(req.expert_id)
        logger.info(
            "API /ask expert=%s year=%s history_turns=%d",
            req.expert_id,
            req.year,
            len(req.history),
        )
        return chat.ask(question, year=req.year, history=req.history or None)

    @api.post("/ask/stream")
    def ask_stream(req: AskRequest) -> StreamingResponse:
        """Ask an expert and stream the verified answer as post-verification SSE events.

        Citations are verified against retrieved chunks before streaming `token` events
        so fabricated quotes are never emitted to clients.
        """
        question = req.question.strip()
        if not question:
            raise HTTPException(status_code=422, detail="question must not be blank")
        chat = _get_chat(req.expert_id)
        logger.info(
            "API /ask/stream expert=%s year=%s history_turns=%d",
            req.expert_id,
            req.year,
            len(req.history),
        )
        answer = chat.ask(question, year=req.year, history=req.history or None)
        return StreamingResponse(
            _stream_sse_events(answer),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache"},
        )

    return api


app = create_app()
