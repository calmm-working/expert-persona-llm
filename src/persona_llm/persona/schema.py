"""Pydantic schema for expert persona YAML configuration."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EXPERT_ID_RE = re.compile(r"^[a-z0-9_]+$")


class SignaturePhrase(BaseModel):
    """A verbatim phrase extracted from an expert's source corpus."""

    model_config = ConfigDict(extra="forbid")

    text: str
    source_doc_id: str

    @field_validator("text", "source_doc_id")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field must not be empty")
        return value.strip()


class FewShot(BaseModel):
    """A grounded Q&A example derived from the expert's original writings."""

    model_config = ConfigDict(extra="forbid")

    question: str
    answer: str
    source_doc_id: str

    @field_validator("question", "answer", "source_doc_id")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field must not be empty")
        return value.strip()


class VoiceConfig(BaseModel):
    """Voice, tone, signature phrases, and anti-patterns for an expert."""

    model_config = ConfigDict(extra="forbid")

    tone: list[str] = Field(default_factory=list)
    signature_phrases: list[SignaturePhrase] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)


class PersonaConfig(BaseModel):
    """Complete config-driven specification of an expert persona."""

    model_config = ConfigDict(extra="forbid")

    expert_id: str
    display_name: str
    status: Literal["draft", "reviewed"] = "draft"
    language: str = "en"
    domain_description: str
    in_scope_topics: list[str] = Field(default_factory=list)
    out_of_scope_examples: list[str] = Field(default_factory=list)
    voice: VoiceConfig
    reasoning_framework: list[str]
    answer_rules: list[str] = Field(default_factory=list)
    refusal_message: str
    few_shots: list[FewShot] = Field(default_factory=list)

    @field_validator("expert_id")
    @classmethod
    def _validate_expert_id(cls, value: str) -> str:
        if not _EXPERT_ID_RE.match(value):
            raise ValueError(f"expert_id '{value}' must match ^[a-z0-9_]+$")
        return value

    @field_validator("display_name", "refusal_message")
    @classmethod
    def _validate_non_empty_str(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Field must not be empty")
        return value.strip()

    @field_validator("reasoning_framework")
    @classmethod
    def _validate_reasoning_framework(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("reasoning_framework must contain at least one item")
        return cleaned
