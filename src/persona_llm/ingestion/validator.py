"""Validation rules and reporting for ingested expert documents."""

import hashlib
import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel

from persona_llm.ingestion.models import Document

IssueCode = Literal[
    "EMPTY_TEXT",
    "TOO_SHORT",
    "DUPLICATE_ID",
    "DUPLICATE_TEXT",
    "MISSING_METADATA",
    "ENCODING_ARTIFACT",
    "EXPERT_MISMATCH",
]
IssueSeverity = Literal["error", "warning"]

_WHITESPACE_RE = re.compile(r"\s+")
_ENCODING_ARTIFACTS: tuple[str, ...] = (
    "\ufffd",
    "Ã©",
    "â€™",
    "â€œ",
    "Ã¢",
    "â€“",
    "â€”",
)


class Issue(BaseModel):
    """A single validation finding on a document."""

    doc_id: str
    code: IssueCode
    severity: IssueSeverity
    message: str


class ValidationReport(BaseModel):
    """Result of validating a batch of documents for an expert."""

    valid: list[Document]
    issues: list[Issue]
    total_docs: int = 0

    def to_markdown(self) -> str:
        """Render a Markdown summary with issue counts by code and detailed findings."""
        total = self.total_docs if self.total_docs > 0 else len(self.valid)
        lines: list[str] = [
            "# Validation Report",
            "",
            f"- **Total documents**: {total}",
            f"- **Valid documents**: {len(self.valid)}",
            f"- **Rejected documents**: {max(total - len(self.valid), 0)}",
            f"- **Total issues**: {len(self.issues)}",
            "",
            "## Issue Counts by Code",
            "",
        ]

        if not self.issues:
            lines.append("No issues found.")
            return "\n".join(lines) + "\n"

        counts: Counter[tuple[str, str]] = Counter((i.code, i.severity) for i in self.issues)
        lines.extend(
            [
                "| Code | Severity | Count |",
                "| --- | --- | ---: |",
            ]
        )
        for (code, severity), count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"| `{code}` | {severity} | {count} |")

        lines.extend(
            [
                "",
                "## Issues",
                "",
                "| Doc ID | Code | Severity | Message |",
                "| --- | --- | --- | --- |",
            ]
        )
        for issue in self.issues:
            safe_msg = issue.message.replace("|", "\\|").replace("\n", " ")
            lines.append(f"| `{issue.doc_id}` | `{issue.code}` | {issue.severity} | {safe_msg} |")

        return "\n".join(lines) + "\n"


def _normalize_text_for_hash(text: str) -> str:
    """Collapse whitespace and lowercase text for duplicate detection."""
    return _WHITESPACE_RE.sub(" ", text.strip()).lower()


def _find_encoding_artifacts(text: str) -> list[str]:
    """Return distinct encoding/mojibake markers found in text."""
    return [marker for marker in _ENCODING_ARTIFACTS if marker in text]


def validate_documents(
    docs: list[Document],
    expert_id: str,
    min_chars: int = 200,
) -> ValidationReport:
    """Validate documents against DATA_SPEC rules and separate valid docs from errors."""
    valid: list[Document] = []
    issues: list[Issue] = []
    seen_ids: set[str] = set()
    seen_text_hashes: set[str] = set()

    for doc in docs:
        doc_issues: list[Issue] = []

        if doc.expert_id != expert_id:
            doc_issues.append(
                Issue(
                    doc_id=doc.doc_id,
                    code="EXPERT_MISMATCH",
                    severity="error",
                    message=f"Expected expert_id '{expert_id}', got '{doc.expert_id}'.",
                )
            )

        stripped = doc.text.strip()
        if not stripped:
            doc_issues.append(
                Issue(
                    doc_id=doc.doc_id,
                    code="EMPTY_TEXT",
                    severity="error",
                    message="Document text is empty.",
                )
            )
        elif len(stripped) < min_chars:
            doc_issues.append(
                Issue(
                    doc_id=doc.doc_id,
                    code="TOO_SHORT",
                    severity="error",
                    message=f"Document length {len(stripped)} is below min_chars={min_chars}.",
                )
            )

        if doc.doc_id in seen_ids:
            doc_issues.append(
                Issue(
                    doc_id=doc.doc_id,
                    code="DUPLICATE_ID",
                    severity="error",
                    message=f"Duplicate doc_id '{doc.doc_id}'.",
                )
            )
        else:
            seen_ids.add(doc.doc_id)

        if stripped:
            normalized = _normalize_text_for_hash(stripped)
            text_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
            if text_hash in seen_text_hashes:
                doc_issues.append(
                    Issue(
                        doc_id=doc.doc_id,
                        code="DUPLICATE_TEXT",
                        severity="error",
                        message="Document text duplicates a previous document.",
                    )
                )
            else:
                seen_text_hashes.add(text_hash)

        missing_fields: list[str] = []
        if doc.year is None:
            missing_fields.append("year")
        if not doc.source_url.strip():
            missing_fields.append("source_url")
        if not doc.title.strip():
            missing_fields.append("title")
        if missing_fields:
            doc_issues.append(
                Issue(
                    doc_id=doc.doc_id,
                    code="MISSING_METADATA",
                    severity="warning",
                    message=f"Missing metadata fields: {', '.join(missing_fields)}.",
                )
            )

        artifacts = _find_encoding_artifacts(doc.text)
        if artifacts:
            doc_issues.append(
                Issue(
                    doc_id=doc.doc_id,
                    code="ENCODING_ARTIFACT",
                    severity="warning",
                    message=f"Found encoding artifacts: {', '.join(repr(a) for a in artifacts)}.",
                )
            )

        issues.extend(doc_issues)
        has_error = any(issue.severity == "error" for issue in doc_issues)
        if not has_error:
            valid.append(doc)

    return ValidationReport(valid=valid, issues=issues, total_docs=len(docs))
