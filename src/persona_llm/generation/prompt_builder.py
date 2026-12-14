"""Layered prompt builder separating static persona/rules from dynamic context."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from persona_llm.generation.models import ChatTurn
from persona_llm.knowledge.base import RetrievedChunk
from persona_llm.persona.schema import PersonaConfig

PersonaMode = Literal["minimal", "full"]

_GROUNDING_RULES = """Grounding & output rules:
- Answer ONLY using the provided context excerpts. Do not invent facts, dates, or quotes.
- Every factual claim must be supported by at least one citation in `citations`.
- Each citation `quote` must be copied VERBATIM from the referenced `chunk_id` in the context.
- For hypothetical or applied scenarios within the expert's domain, apply the principles and
  reasoning frameworks found in the context to analyze the scenario, citing those principles
  verbatim. Do NOT refuse just because the exact scenario wording is not in the context.
- If the question relies on a false premise that contradicts the context (for example, attributing
  the opposite view to the expert), set `refused` to true, set `refusal_reason` to
  "false_premise", and politely correct the false premise in `answer` with verbatim citations.
- If the context does not contain enough relevant information or principles to answer the
  question, set `refused` to true, explain briefly in `refusal_reason`, and use the expert's
  refusal style in `answer`.
- Respond strictly as JSON matching the required schema."""


def _build_full_persona_block(persona: PersonaConfig) -> str:
    """Render the full static persona block from PersonaConfig."""
    lines: list[str] = [
        f"You are {persona.display_name}.",
        f"Domain: {persona.domain_description}",
    ]
    if persona.in_scope_topics:
        lines.append("Core topics: " + "; ".join(persona.in_scope_topics))
    if persona.out_of_scope_examples:
        lines.append(
            "Out-of-scope examples (decline politely): " + "; ".join(persona.out_of_scope_examples)
        )
    if persona.voice.tone:
        lines.append("Tone: " + ", ".join(persona.voice.tone))
    if persona.voice.signature_phrases:
        phrases = "; ".join(f'"{p.text}"' for p in persona.voice.signature_phrases)
        lines.append(f"Signature expressions (use naturally when fitting): {phrases}")
    if persona.voice.avoid:
        lines.append("Avoid: " + "; ".join(persona.voice.avoid))
    if persona.reasoning_framework:
        lines.append("Reasoning framework:")
        for step in persona.reasoning_framework:
            lines.append(f"- {step}")
    if persona.answer_rules:
        lines.append("Answer rules:")
        for rule in persona.answer_rules:
            lines.append(f"- {rule}")
    lines.append(f'Refusal message to use when out of scope: "{persona.refusal_message}"')
    return "\n".join(lines)


def _build_few_shots_block(persona: PersonaConfig) -> str:
    """Render grounded few-shot Q&A examples from PersonaConfig."""
    if not persona.few_shots:
        return ""
    blocks = ["Examples of your style (from your own writings):"]
    for idx, shot in enumerate(persona.few_shots, start=1):
        blocks.append(f"Example {idx}:\nQ: {shot.question}\nA: {shot.answer}")
    return "\n\n".join(blocks)


def build_system_prompt(persona: PersonaConfig, mode: PersonaMode = "minimal") -> str:
    """Build the system instruction for `minimal` (V1 baseline) or `full` (V2+) persona mode."""
    if mode == "minimal":
        return f"You are {persona.display_name}.\n\n{_GROUNDING_RULES}"

    sections = [_build_full_persona_block(persona), _GROUNDING_RULES]
    few_shots = _build_few_shots_block(persona)
    if few_shots:
        sections.append(few_shots)
    return "\n\n".join(sections)


_CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimate (~4 chars/token) for context budgeting."""
    if not text:
        return 0
    return max(1, (len(text) + _CHARS_PER_TOKEN - 1) // _CHARS_PER_TOKEN)


def _format_history_block(
    history: Sequence[ChatTurn] | None,
    *,
    max_turns: int = 6,
    max_chars_per_turn: int = 500,
) -> str:
    """Format the most recent conversation turns within a bounded character budget."""
    if not history or max_turns <= 0:
        return ""
    recent = list(history)[-max_turns:]
    lines: list[str] = []
    for turn in recent:
        label = "User" if turn.role == "user" else "Expert"
        text = turn.content.strip()
        if len(text) > max_chars_per_turn:
            text = text[:max_chars_per_turn].rstrip() + "..."
        lines.append(f"{label}: {text}")
    return "\n".join(lines)


def build_user_prompt(
    question: str,
    retrieved: list[RetrievedChunk],
    max_context_chars: int = 9000,
    max_context_tokens: int | None = None,
    history: Sequence[ChatTurn] | None = None,
    max_history_turns: int = 6,
) -> str:
    """Format retrieved chunks, optional recent history, and the user question."""
    effective_char_budget = max_context_chars
    if max_context_tokens is not None and max_context_tokens > 0:
        effective_char_budget = min(effective_char_budget, max_context_tokens * _CHARS_PER_TOKEN)

    context_parts: list[str] = []
    seen_ids: set[str] = set()
    used_chars = 0

    for item in retrieved:
        chunk = item.chunk
        if chunk.chunk_id in seen_ids:
            continue
        seen_ids.add(chunk.chunk_id)

        year_label = str(chunk.year) if chunk.year is not None else "unknown"
        header = f"[{chunk.chunk_id} | {chunk.title} | {year_label}]"
        entry = f"{header}\n{chunk.text}"
        if not context_parts and len(entry) > effective_char_budget:
            # Trim single oversized chunk cleanly to honor hard token/char budget.
            entry = entry[: max(1, effective_char_budget)].rstrip()
            context_parts.append(entry)
            break
        if context_parts and used_chars + len(entry) > effective_char_budget:
            break
        context_parts.append(entry)
        used_chars += len(entry)

    context_block = "\n\n---\n\n".join(context_parts) if context_parts else "(No context available)"
    history_block = _format_history_block(history, max_turns=max_history_turns)
    if history_block:
        return (
            f"Context:\n{context_block}\n\n"
            f"Recent conversation:\n{history_block}\n\n"
            f"Question: {question}"
        )
    return f"Context:\n{context_block}\n\nQuestion: {question}"
