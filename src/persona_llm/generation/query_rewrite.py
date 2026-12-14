"""Query rewriting and publication-year extraction using LIGHT_MODEL (task T13)."""

from __future__ import annotations

import logging
import re

from pydantic import BaseModel, Field

from persona_llm.llm.base import LLMClient, Usage
from persona_llm.persona.schema import PersonaConfig

logger = logging.getLogger(__name__)

_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2})\b")
_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)

_REWRITE_SYSTEM = """You rewrite user questions into concise search queries for retrieval.
Rules:
- Preserve key technical/domain terms and remove conversational filler.
- If the question asks specifically about a single publication year (e.g. "in 2008"),
  extract that integer into `year`.
- If the question mentions multiple years or no specific year, set `year` to null.
- Optionally summarize the core subject in `topic`.
- Respond strictly as JSON matching the required schema."""


class RewrittenQuery(BaseModel):
    """Structured output of query rewriting and year/topic extraction."""

    search_query: str = Field(min_length=1)
    year: int | None = Field(default=None, ge=1900, le=2100)
    topic: str | None = None


def extract_year_fallback(question: str) -> int | None:
    """Extract a single unambiguous 4-digit year (1900-2099) from `question`, or None."""
    matches = sorted({int(m) for m in _YEAR_RE.findall(question)})
    if len(matches) == 1:
        return matches[0]
    return None


def rewrite_query(
    question: str,
    persona: PersonaConfig,
    llm: LLMClient,
) -> tuple[RewrittenQuery, Usage]:
    """Use a lightweight LLM to rewrite `question` for retrieval and extract optional year."""
    prompt = (
        f"Expert: {persona.display_name}\n"
        f"Domain: {persona.domain_description}\n"
        f"User question: {question}"
    )
    raw, usage = llm.generate(
        system=_REWRITE_SYSTEM,
        prompt=prompt,
        response_schema=RewrittenQuery,
    )
    cleaned = raw.strip()
    fence = _FENCE_RE.match(cleaned)
    if fence:
        cleaned = fence.group(1).strip()

    try:
        parsed = RewrittenQuery.model_validate_json(cleaned)
        if not parsed.search_query.strip():
            raise ValueError("Empty search_query")
        return parsed, usage
    except Exception as exc:
        logger.warning("Query rewrite parse failed (%s); falling back to original question", exc)
        return (
            RewrittenQuery(
                search_query=question.strip() or question,
                year=extract_year_fallback(question),
                topic=None,
            ),
            usage,
        )
