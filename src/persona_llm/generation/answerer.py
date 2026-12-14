"""Answer generation helper wrapping PromptBuilder and LLMClient."""

from __future__ import annotations

import re
from collections.abc import Sequence

from persona_llm.generation.models import ChatTurn, ExpertAnswer, LLMAnswerPayload
from persona_llm.generation.prompt_builder import (
    PersonaMode,
    build_system_prompt,
    build_user_prompt,
)
from persona_llm.knowledge.base import RetrievedChunk
from persona_llm.llm.base import LLMClient
from persona_llm.persona.schema import PersonaConfig

_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


def parse_llm_answer(raw_text: str) -> LLMAnswerPayload:
    """Parse structured JSON returned by an LLM into `LLMAnswerPayload`."""
    cleaned = raw_text.strip()
    fence_match = _FENCE_RE.match(cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return LLMAnswerPayload.model_validate_json(cleaned)


def generate_answer(
    persona: PersonaConfig,
    question: str,
    retrieved: list[RetrievedChunk],
    llm: LLMClient,
    *,
    persona_mode: PersonaMode = "minimal",
    max_context_chars: int = 9000,
    max_context_tokens: int | None = None,
    system_prompt: str | None = None,
    history: Sequence[ChatTurn] | None = None,
) -> ExpertAnswer:
    """Build prompts, invoke `llm.generate` with structured schema, and return an `ExpertAnswer`."""
    system = (
        system_prompt
        if system_prompt is not None
        else build_system_prompt(persona, mode=persona_mode)
    )
    prompt = build_user_prompt(
        question,
        retrieved,
        max_context_chars=max_context_chars,
        max_context_tokens=max_context_tokens,
        history=history,
    )
    raw_text, usage = llm.generate(
        system=system,
        prompt=prompt,
        response_schema=LLMAnswerPayload,
    )
    payload = parse_llm_answer(raw_text)
    return ExpertAnswer(
        answer=payload.answer,
        citations=payload.citations,
        refused=payload.refused,
        refusal_reason=payload.refusal_reason,
        usage=usage,
    )
