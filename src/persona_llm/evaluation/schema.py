"""Pydantic schemas and loaders for evaluation golden set and judge calibration."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Category = Literal[
    "factual",
    "reasoning",
    "temporal",
    "style",
    "trap_out_of_domain",
    "trap_false_premise",
]

ErrorCode = Literal[
    "RETRIEVAL_MISS",
    "WRONG_YEAR",
    "HALLUCINATION",
    "INCOMPLETE",
    "PERSONA_DRIFT",
    "MISSED_REFUSAL",
    "FALSE_REFUSAL",
    "CITATION_INVALID",
]

_REQUIRES_REFERENCE: set[str] = {"factual", "reasoning", "temporal"}


def _contains_todo(item: GoldenItem) -> bool:
    """Return True if any string field on a GoldenItem contains the placeholder 'TODO'."""
    fields: list[str] = [item.id, item.expert_id, item.question, item.notes]
    if item.reference_answer is not None:
        fields.append(item.reference_answer)
    fields.extend(item.expected_sources)
    return any("TODO" in val for val in fields)


class GoldenItem(BaseModel):
    """A single evaluation question in `eval/golden_set.jsonl`."""

    model_config = ConfigDict(extra="forbid")

    id: str
    expert_id: str
    category: Category
    question: str
    reference_answer: str | None = None
    expected_sources: list[str] = Field(default_factory=list)
    expected_year: int | None = None
    must_refuse: bool
    smoke: bool = False
    notes: str = ""

    @model_validator(mode="after")
    def _validate_invariants(self) -> GoldenItem:
        expected_refuse = self.category.startswith("trap_")
        if self.must_refuse != expected_refuse:
            raise ValueError(
                f"Item '{self.id}': must_refuse={self.must_refuse} conflicts with "
                f"category '{self.category}'"
            )

        if self.category in _REQUIRES_REFERENCE and (
            self.reference_answer is None or not self.reference_answer.strip()
        ):
            raise ValueError(
                f"Item '{self.id}': category '{self.category}' requires a reference_answer"
            )

        if self.category == "temporal" and self.expected_year is None and not _contains_todo(self):
            raise ValueError(f"Item '{self.id}': category 'temporal' requires an expected_year")

        return self


class CalibrationItem(BaseModel):
    """A human-labeled sample in `eval/judge_calibration.jsonl`."""

    model_config = ConfigDict(extra="forbid")

    id: str
    golden_id: str
    question: str
    answer: str
    reference_answer: str | None = None
    context_chunk_ids: list[str] = Field(default_factory=list)
    context_text: str = ""
    expert_id: str = ""
    human_correctness: int | None = Field(default=None, ge=1, le=5)
    human_faithful: bool | None = None
    human_persona: int | None = Field(default=None, ge=1, le=5)
    notes: str = ""


def load_golden_set(path: str | Path, allow_todo: bool = False) -> list[GoldenItem]:
    """Load and validate all items from a golden set JSONL file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Golden set file not found: {file_path}")

    items: list[GoldenItem] = []
    seen_ids: set[str] = set()

    for line_no, raw_line in enumerate(file_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON at {file_path}:{line_no}: {exc}") from exc

        try:
            item = GoldenItem.model_validate(payload)
        except Exception as exc:
            raise ValueError(f"Schema error at {file_path}:{line_no}: {exc}") from exc

        if item.id in seen_ids:
            raise ValueError(f"Duplicate golden item id '{item.id}' at {file_path}:{line_no}")
        seen_ids.add(item.id)

        if not allow_todo and _contains_todo(item):
            raise ValueError(
                f"Golden item '{item.id}' at {file_path}:{line_no} still contains 'TODO'"
            )

        items.append(item)

    return items


def load_calibration_set(path: str | Path) -> list[CalibrationItem]:
    """Load human-labeled calibration items from a JSONL file."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Calibration file not found: {file_path}")

    items: list[CalibrationItem] = []
    seen_ids: set[str] = set()
    for line_no, raw_line in enumerate(file_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            item = CalibrationItem.model_validate_json(line)
        except Exception as exc:
            raise ValueError(f"Invalid calibration item at {file_path}:{line_no}: {exc}") from exc
        if item.id in seen_ids:
            raise ValueError(f"Duplicate calibration id '{item.id}' at {file_path}:{line_no}")
        seen_ids.add(item.id)
        items.append(item)
    return items


def golden_set_sha256(path: str | Path) -> str:
    """Compute a stable SHA256 hex digest of the golden set file for reproducibility."""
    data = Path(path).read_bytes()
    return hashlib.sha256(data).hexdigest()
