"""Data models for ingested expert documents and chunks."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

DocumentFormat = Literal["markdown", "html", "pdf"]


class Document(BaseModel):
    """Normalized source document authored by an expert."""

    doc_id: str
    expert_id: str
    title: str
    text: str
    format: DocumentFormat
    source_url: str
    published_date: date | None = None
    year: int | None = None


class Chunk(BaseModel):
    """Deterministic text chunk derived from a validated Document."""

    chunk_id: str
    doc_id: str
    expert_id: str
    text: str
    section: str | None = None
    title: str
    source_url: str
    year: int | None = None
