"""Deterministic offline FakeLLM and FakeEmbedder for unit tests."""

from __future__ import annotations

import hashlib
import math
import re
import time

from pydantic import BaseModel

from persona_llm.llm.base import Usage

_WORD_RE = re.compile(r"[a-z0-9]+")


class FakeLLM:
    """In-memory LLM double that returns canned responses in sequence."""

    def __init__(self, responses: list[str] | None = None) -> None:
        self._responses: list[str] = list(responses) if responses else [""]
        self.calls: int = 0
        self.last_system: str = ""
        self.last_prompt: str = ""
        self.last_schema: type[BaseModel] | None = None

    def generate(
        self,
        system: str,
        prompt: str,
        response_schema: type[BaseModel] | None = None,
    ) -> tuple[str, Usage]:
        """Return the next canned response (repeating the last one once exhausted)."""
        start = time.perf_counter()
        idx = min(self.calls, len(self._responses) - 1)
        response = self._responses[idx]

        self.calls += 1
        self.last_system = system
        self.last_prompt = prompt
        self.last_schema = response_schema

        latency_ms = max((time.perf_counter() - start) * 1000.0, 0.0)
        usage = Usage(
            input_tokens=max(len(system.split()) + len(prompt.split()), 1),
            output_tokens=max(len(response.split()), 0),
            latency_ms=latency_ms,
            model="fake",
        )
        return response, usage


class FakeEmbedder:
    """Deterministic offline embedder using signed feature hashing over text tokens."""

    def __init__(self, dim: int = 64) -> None:
        if dim <= 0:
            raise ValueError("dim must be positive")
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = _WORD_RE.findall(text.lower())
        if not tokens:
            tokens = [text]

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[bucket] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return deterministic L2-normalized vectors for each input text."""
        return [self._embed_one(t) for t in texts]
