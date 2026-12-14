"""Gemini LLM and Embedder implementations using `google-genai` >= 3.5."""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel

from persona_llm.config import Settings, get_settings
from persona_llm.llm.base import Usage

logger = logging.getLogger(__name__)


def _is_retryable(exc: Exception) -> bool:
    """Return True for transient Gemini API / network errors worth retrying."""
    if isinstance(exc, genai_errors.APIError):
        code = getattr(exc, "code", None)
        return code in {408, 429, 500, 502, 503, 504}
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int) and status_code in {408, 429, 500, 502, 503, 504}:
        return True
    return isinstance(exc, (TimeoutError, ConnectionError))


_RETRY_IN_RE = re.compile(r"retry in\s+([0-9]+(?:\.[0-9]+)?)s", re.IGNORECASE)
_RETRY_DELAY_RE = re.compile(r"retryDelay['\"]?\s*:\s*['\"]?([0-9]+(?:\.[0-9]+)?)s", re.IGNORECASE)


def _parse_retry_delay(exc: Exception) -> float | None:
    """Extract server-suggested retry delay in seconds from a Gemini 429 error, if present."""
    msg = str(exc)
    for pattern in (_RETRY_IN_RE, _RETRY_DELAY_RE):
        match = pattern.search(msg)
        if match:
            return float(match.group(1))
    return None


def _with_backoff(
    fn: Any, max_retries: int, base_delay: float, max_retry_delay: float = 120.0
) -> Any:
    """Call `fn()` with exponential backoff (respecting server `retryDelay`) on retryable errors."""
    attempt = 0
    while True:
        try:
            return fn()
        except Exception as exc:
            attempt += 1
            hinted = _parse_retry_delay(exc)
            if hinted is not None and hinted > max_retry_delay:
                logger.error(
                    "Gemini quota exhausted (server retryDelay=%.0fs > %.0fs); aborting retries.",
                    hinted,
                    max_retry_delay,
                )
                raise
            if attempt > max_retries or not _is_retryable(exc):
                raise
            exp_delay = base_delay * (2 ** (attempt - 1))
            sleep_s = max(exp_delay, hinted + 1.0) if hinted is not None else exp_delay
            logger.warning(
                "Transient Gemini error (%s); retrying in %.1fs (attempt %d/%d)",
                exc,
                sleep_s,
                attempt,
                max_retries,
            )
            time.sleep(sleep_s)


class GeminiClient:
    """LLMClient backed by the Gemini Interactions API (`client.interactions.create`)."""

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        settings: Settings | None = None,
        max_retries: int = 3,
        retry_base_delay: float = 1.0,
    ) -> None:
        cfg = settings or get_settings()
        self.model = model or cfg.gen_model
        key = api_key if api_key is not None else cfg.gemini_api_key
        if not key:
            raise ValueError("GEMINI_API_KEY is required to initialize GeminiClient.")
        self._client = genai.Client(
            api_key=key,
            http_options=genai_types.HttpOptions(
                retry_options=genai_types.HttpRetryOptions(attempts=1),
            ),
        )
        self._max_retries = max_retries
        self._retry_base_delay = retry_base_delay

    def generate(
        self,
        system: str,
        prompt: str,
        response_schema: type[BaseModel] | None = None,
    ) -> tuple[str, Usage]:
        """Generate text (or JSON matching `response_schema`) and log usage/latency."""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "input": prompt,
            "store": False,
        }
        if system.strip():
            kwargs["system_instruction"] = system
        if response_schema is not None:
            kwargs["response_format"] = response_schema.model_json_schema()

        start = time.perf_counter()
        interaction = _with_backoff(
            lambda: self._client.interactions.create(**kwargs),
            max_retries=self._max_retries,
            base_delay=self._retry_base_delay,
        )
        latency_ms = (time.perf_counter() - start) * 1000.0

        text = interaction.output_text or ""
        raw_usage = getattr(interaction, "usage", None)
        input_tokens = int(getattr(raw_usage, "total_input_tokens", 0) or 0)
        output_tokens = int(getattr(raw_usage, "total_output_tokens", 0) or 0)
        cached_tokens = int(getattr(raw_usage, "total_cached_tokens", 0) or 0)

        usage = Usage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            latency_ms=latency_ms,
            model=self.model,
        )
        logger.info(
            "LLM call model=%s input_tokens=%d cached_tokens=%d output_tokens=%d latency_ms=%.1f",
            usage.model,
            usage.input_tokens,
            usage.cached_tokens,
            usage.output_tokens,
            usage.latency_ms,
        )
        return text, usage


class GeminiEmbedder:
    """Embedder backed by `client.models.embed_content` with batching and backoff retry."""

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        settings: Settings | None = None,
        batch_size: int = 100,
        max_retries: int = 5,
        retry_base_delay: float = 1.0,
    ) -> None:
        cfg = settings or get_settings()
        self.model = model or cfg.embed_model
        key = api_key if api_key is not None else cfg.gemini_api_key
        if not key:
            raise ValueError("GEMINI_API_KEY is required to initialize GeminiEmbedder.")
        if batch_size <= 0:
            raise ValueError("batch_size must be positive")
        self._client = genai.Client(
            api_key=key,
            http_options=genai_types.HttpOptions(
                retry_options=genai_types.HttpRetryOptions(attempts=1),
            ),
        )
        self._batch_size = batch_size
        self._max_retries = max_retries
        self._retry_base_delay = retry_base_delay

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts in batches, retrying transient errors with exponential backoff."""
        if not texts:
            return []

        vectors: list[list[float]] = []
        for start_idx in range(0, len(texts), self._batch_size):
            batch = texts[start_idx : start_idx + self._batch_size]
            batch_contents = [
                genai_types.Content(parts=[genai_types.Part.from_text(text=t)]) for t in batch
            ]
            t0 = time.perf_counter()
            response = _with_backoff(
                lambda c=batch_contents: self._client.models.embed_content(
                    model=self.model,
                    contents=c,
                ),
                max_retries=self._max_retries,
                base_delay=self._retry_base_delay,
            )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            embeddings = response.embeddings or []
            if len(embeddings) != len(batch):
                raise RuntimeError(
                    f"Expected {len(batch)} embeddings, got {len(embeddings)} from {self.model}"
                )
            for emb in embeddings:
                vectors.append([float(x) for x in (emb.values or [])])

            logger.info(
                "Embed call model=%s batch_size=%d latency_ms=%.1f",
                self.model,
                len(batch),
                latency_ms,
            )

        return vectors
