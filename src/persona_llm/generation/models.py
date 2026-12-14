"""Data models for grounded expert answers and citations."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from persona_llm.llm.base import Usage


class ChatTurn(BaseModel):
    """A single turn in a multi-turn conversation history."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class Citation(BaseModel):
    """A verbatim quote referencing a specific retrieved chunk."""

    chunk_id: str
    quote: str


class LLMAnswerPayload(BaseModel):
    """Structured JSON schema returned by the LLM (without runtime usage metadata)."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    refused: bool = False
    refusal_reason: str | None = None


class ExpertAnswer(BaseModel):
    """Final answer returned by ExpertChat, including validated citations and LLM usage."""

    answer: str
    citations: list[Citation] = Field(default_factory=list)
    refused: bool = False
    refusal_reason: str | None = None
    usage: Usage = Field(default_factory=Usage)
