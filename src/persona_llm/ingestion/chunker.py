"""Deterministic character-based document chunker with section tracking."""

from __future__ import annotations

import re

from persona_llm.ingestion.models import Chunk, Document

_BLANK_LINES_RE = re.compile(r"\n{2,}")
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


def _hard_split(text: str, max_chars: int) -> list[str]:
    """Split a single overly long piece on word boundaries (or hard-cut) to <= max_chars."""
    pieces: list[str] = []
    remaining = text.strip()
    while remaining:
        if len(remaining) <= max_chars:
            pieces.append(remaining)
            break
        cut = remaining.rfind(" ", 0, max_chars + 1)
        if cut <= 0:
            cut = max_chars
        part = remaining[:cut].strip()
        if part:
            pieces.append(part)
        remaining = remaining[cut:].strip()
    return pieces


def _split_long_paragraph(paragraph: str, max_chars: int) -> list[str]:
    """Split a paragraph longer than max_chars by sentence boundaries, then words if needed."""
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(paragraph) if s.strip()]
    units: list[str] = []
    current = ""

    for sentence in sentences:
        if len(sentence) > max_chars:
            if current:
                units.append(current)
                current = ""
            units.extend(_hard_split(sentence, max_chars))
            continue

        if not current:
            current = sentence
        elif len(current) + 1 + len(sentence) <= max_chars:
            current = f"{current} {sentence}"
        else:
            units.append(current)
            current = sentence

    if current:
        units.append(current)
    return units


def _overlap_tail(text: str, max_len: int) -> str:
    """Take up to `max_len` trailing characters, snapping forward to a word boundary."""
    if max_len <= 0 or not text:
        return ""
    if len(text) <= max_len:
        return text.strip()
    tail = text[-max_len:]
    space_idx = tail.find(" ")
    if 0 < space_idx < len(tail) - 1:
        tail = tail[space_idx + 1 :]
    return tail.strip()


def chunk_document(
    doc: Document,
    max_chars: int = 1500,
    overlap_chars: int = 200,
) -> list[Chunk]:
    """Split a Document into deterministic, non-empty Chunks within `max_chars`."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap_chars < 0 or overlap_chars >= max_chars:
        raise ValueError("overlap_chars must satisfy 0 <= overlap_chars < max_chars")

    raw_text = doc.text.strip()
    if not raw_text:
        return []

    paragraphs = [p.strip() for p in _BLANK_LINES_RE.split(raw_text) if p.strip()]
    segments: list[tuple[str, str | None]] = []
    current_section: str | None = None

    for para in paragraphs:
        first_line = para.splitlines()[0].strip()
        heading_match = _HEADING_RE.match(first_line)
        if heading_match and "\n" not in para:
            current_section = heading_match.group(1).strip()
            segments.append((para, current_section))
            continue

        if len(para) <= max_chars:
            segments.append((para, current_section))
        else:
            for unit in _split_long_paragraph(para, max_chars):
                segments.append((unit, current_section))

    raw_chunks: list[tuple[str, str | None]] = []
    buf: list[str] = []
    buf_section: str | None = None

    def _flush() -> str:
        text = "\n\n".join(buf).strip()
        if text:
            raw_chunks.append((text, buf_section))
        buf.clear()
        return text

    for unit, section in segments:
        if not buf:
            buf.append(unit)
            buf_section = section
            continue

        if section != buf_section:
            _flush()
            buf.append(unit)
            buf_section = section
            continue

        candidate = "\n\n".join([*buf, unit])
        if len(candidate) <= max_chars:
            buf.append(unit)
            continue

        prev_text = _flush()
        buf_section = section

        if overlap_chars > 0:
            available = max_chars - len(unit) - 2
            tail = _overlap_tail(prev_text, min(overlap_chars, available))
            if tail:
                buf.append(tail)
        buf.append(unit)

    if buf:
        _flush()

    return [
        Chunk(
            chunk_id=f"{doc.doc_id}::{idx:04d}",
            doc_id=doc.doc_id,
            expert_id=doc.expert_id,
            text=text,
            section=section,
            title=doc.title,
            source_url=doc.source_url,
            year=doc.year,
        )
        for idx, (text, section) in enumerate(raw_chunks)
    ]
