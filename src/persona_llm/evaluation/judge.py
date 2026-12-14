"""LLM-as-a-judge evaluator using versioned prompts in `evaluation/prompts/`."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, Field

from persona_llm.llm.base import LLMClient
from persona_llm.persona.schema import PersonaConfig

JUDGE_PROMPT_VERSION = "v1"
_PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
_FENCE_RE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.DOTALL | re.IGNORECASE)


def _strip_fence(raw: str) -> str:
    cleaned = raw.strip()
    match = _FENCE_RE.match(cleaned)
    return match.group(1).strip() if match else cleaned


def _load_prompt(name: str, version: str = JUDGE_PROMPT_VERSION) -> str:
    path = _PROMPTS_DIR / f"{name}_{version}.txt"
    return path.read_text(encoding="utf-8").strip()


class CorrectnessJudgment(BaseModel):
    """Structured output for answer correctness evaluation (1..5)."""

    score: int = Field(ge=1, le=5)
    reason: str = ""


class FaithfulnessJudgment(BaseModel):
    """Structured output for claim-level faithfulness evaluation."""

    supported_claims: int = Field(ge=0)
    total_claims: int = Field(ge=0)
    reason: str = ""

    @property
    def ratio(self) -> float:
        """Return fraction of supported claims clamped to [0, 1]."""
        if self.total_claims <= 0:
            return 1.0
        return max(0.0, min(1.0, self.supported_claims / self.total_claims))


class PersonaJudgment(BaseModel):
    """Structured output for persona consistency evaluation (1..5)."""

    score: int = Field(ge=1, le=5)
    reason: str = ""


class LLMJudge:
    """Evaluates correctness, faithfulness, and persona consistency via an LLMClient."""

    def __init__(
        self,
        llm: LLMClient,
        prompt_version: str = JUDGE_PROMPT_VERSION,
    ) -> None:
        self._llm = llm
        self.prompt_version = prompt_version
        self._correctness_sys = _load_prompt("correctness", prompt_version)
        self._faithfulness_sys = _load_prompt("faithfulness", prompt_version)
        self._persona_sys = _load_prompt("persona", prompt_version)

    def score_correctness(
        self,
        question: str,
        reference_answer: str,
        candidate_answer: str,
    ) -> CorrectnessJudgment:
        """Score candidate answer against reference answer on a 1..5 scale."""
        prompt = (
            f"Question:\n{question}\n\n"
            f"Reference Answer:\n{reference_answer}\n\n"
            f"Candidate Answer:\n{candidate_answer}"
        )
        raw, _ = self._llm.generate(
            system=self._correctness_sys,
            prompt=prompt,
            response_schema=CorrectnessJudgment,
        )
        return CorrectnessJudgment.model_validate_json(_strip_fence(raw))

    def score_faithfulness(
        self,
        context: str,
        candidate_answer: str,
    ) -> FaithfulnessJudgment:
        """Estimate fraction of claims in candidate_answer supported by context."""
        prompt = f"Context:\n{context}\n\nCandidate Answer:\n{candidate_answer}"
        raw, _ = self._llm.generate(
            system=self._faithfulness_sys,
            prompt=prompt,
            response_schema=FaithfulnessJudgment,
        )
        return FaithfulnessJudgment.model_validate_json(_strip_fence(raw))

    def score_persona(
        self,
        persona: PersonaConfig,
        question: str,
        candidate_answer: str,
        reference_excerpts: list[str] | None = None,
    ) -> PersonaJudgment:
        """Score how closely candidate_answer matches the expert's persona (1..5)."""
        excerpts_block = ""
        if reference_excerpts:
            joined = "\n\n---\n\n".join(reference_excerpts[:2])
            excerpts_block = f"\n\nOriginal Expert Excerpts:\n{joined}"

        tone = ", ".join(persona.voice.tone)
        avoid = "; ".join(persona.voice.avoid)
        framework = "; ".join(persona.reasoning_framework)
        prompt = (
            f"Expert: {persona.display_name}\n"
            f"Tone: {tone}\n"
            f"Reasoning framework: {framework}\n"
            f"Avoid: {avoid}"
            f"{excerpts_block}\n\n"
            f"Question:\n{question}\n\n"
            f"Candidate Answer:\n{candidate_answer}"
        )
        raw, _ = self._llm.generate(
            system=self._persona_sys,
            prompt=prompt,
            response_schema=PersonaJudgment,
        )
        return PersonaJudgment.model_validate_json(_strip_fence(raw))
