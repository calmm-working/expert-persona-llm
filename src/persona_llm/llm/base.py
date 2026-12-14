"""Core LLM and Embedder protocols and usage tracking model."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel


class Usage(BaseModel):
    """Token counts and latency recorded for a single LLM call."""

    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    latency_ms: float = 0.0
    model: str = ""


@runtime_checkable
class LLMClient(Protocol):
    """Protocol for text and structured-JSON generation clients."""

    def generate(
        self,
        system: str,
        prompt: str,
        response_schema: type[BaseModel] | None = None,
    ) -> tuple[str, Usage]:
        """Generate a response given system instructions, user prompt, and optional JSON schema."""
        ...


@runtime_checkable
class Embedder(Protocol):
    """Protocol for text embedding providers."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts into float vectors."""
        ...
