"""Live integration tests for GeminiClient and GeminiEmbedder (task T05).

Excluded from `make check`. Run manually with:
    uv run pytest -m live tests/test_gemini_live.py -q
"""

import pytest
from pydantic import BaseModel

from persona_llm.config import get_settings
from persona_llm.llm.gemini import GeminiClient, GeminiEmbedder


class _PingResponse(BaseModel):
    word: str


@pytest.mark.live
def test_gemini_client_generate_and_structured_output() -> None:
    """GeminiClient generates plain text and valid structured JSON with usage metrics."""
    settings = get_settings()
    if not settings.gemini_api_key:
        pytest.skip("GEMINI_API_KEY not configured")

    client = GeminiClient(model=settings.light_model, settings=settings)

    text, usage = client.generate(
        system="Respond concisely.",
        prompt="Reply with the single word: pong",
    )
    assert "pong" in text.lower()
    assert usage.model == settings.light_model
    assert usage.input_tokens > 0
    assert usage.output_tokens > 0
    assert usage.latency_ms > 0

    raw_json, structured_usage = client.generate(
        system="Return JSON matching the schema.",
        prompt="Set word to 'ok'.",
        response_schema=_PingResponse,
    )
    parsed = _PingResponse.model_validate_json(raw_json)
    assert parsed.word.lower() == "ok"
    assert structured_usage.latency_ms > 0


@pytest.mark.live
def test_gemini_embedder_batch() -> None:
    """GeminiEmbedder returns one non-empty float vector per input text."""
    settings = get_settings()
    if not settings.gemini_api_key:
        pytest.skip("GEMINI_API_KEY not configured")

    embedder = GeminiEmbedder(settings=settings, batch_size=2)
    vectors = embedder.embed(
        [
            "Machine learning systems require continuous monitoring.",
            "Berkshire Hathaway values long-term compounding.",
            "Evaluation is critical for LLM applications.",
        ]
    )
    assert len(vectors) == 3
    dim = len(vectors[0])
    assert dim > 0
    assert all(len(v) == dim for v in vectors)
