"""Loaders and text normalization for Markdown, HTML, and PDF expert documents."""

from __future__ import annotations

import logging
import re
import unicodedata
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

import frontmatter
import pymupdf
from bs4 import BeautifulSoup
from pydantic import BaseModel

from persona_llm.ingestion.models import Document, DocumentFormat

logger = logging.getLogger(__name__)

_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z])-\n([a-z])")
_PAGE_NUMBER_RE = re.compile(r"^\s*(?:page\s*\d+|[-–—]\s*\d+\s*[-–—]|\d+)\s*$", re.IGNORECASE)
_FENCE_RE = re.compile(r"^\s*```")


class ManifestEntry(BaseModel):
    """One line in `data/raw/<expert_id>/manifest.jsonl`."""

    doc_id: str
    expert_id: str
    title: str
    source_url: str
    local_path: str
    format: DocumentFormat
    published_date: date | None = None
    year: int | None = None
    downloaded_at: datetime | None = None
    sha256: str = ""


def normalize_text(text: str) -> str:
    """Apply NFKC normalization, Unix newlines, and whitespace cleanup while preserving code."""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")

    lines = normalized.split("\n")
    cleaned: list[str] = []
    in_code_block = False

    for line in lines:
        if _FENCE_RE.match(line):
            in_code_block = not in_code_block
            cleaned.append(line.rstrip())
            continue

        if in_code_block:
            cleaned.append(line.rstrip())
        else:
            stripped = line.rstrip()
            # Preserve leading indentation for markdown lists/quotes; collapse internal spaces.
            leading_len = len(stripped) - len(stripped.lstrip(" \t"))
            prefix = stripped[:leading_len].replace("\t", "  ")
            body = _MULTI_SPACE_RE.sub(" ", stripped[leading_len:])
            cleaned.append(f"{prefix}{body}" if body else "")

    joined = "\n".join(cleaned)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def _replace_markdown_images(text: str) -> str:
    """Replace Markdown images with their alt text outside fenced code blocks."""
    lines = text.split("\n")
    out: list[str] = []
    in_code_block = False

    for line in lines:
        if _FENCE_RE.match(line):
            in_code_block = not in_code_block
            out.append(line)
            continue
        out.append(line if in_code_block else _MD_IMAGE_RE.sub(r"\1", line))

    return "\n".join(out)


def _read_text_with_fallback(path: Path) -> str:
    """Read text as UTF-8, falling back to cp1252 for legacy Windows-1252 HTML files."""
    raw_bytes = path.read_bytes()
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes.decode("cp1252", errors="replace")


def load_markdown(path: Path) -> tuple[str, dict[str, Any]]:
    """Load a Markdown file, stripping YAML front matter and returning (text, metadata)."""
    raw = _read_text_with_fallback(path)
    post = frontmatter.loads(raw)
    content = _replace_markdown_images(post.content)
    return normalize_text(content), dict(post.metadata)


def load_html(path: Path) -> str:
    """Load an HTML file, removing script/style/nav while keeping paragraphs and headings."""
    raw = _read_text_with_fallback(path)
    soup = BeautifulSoup(raw, "html.parser")

    for tag in soup(["script", "style", "nav", "noscript"]):
        tag.decompose()

    for img in soup.find_all("img"):
        alt = (img.get("alt") or "").strip()
        img.replace_with(alt)

    for br in soup.find_all("br"):
        br.replace_with("\n")

    for level in range(1, 7):
        for heading in soup.find_all(f"h{level}"):
            heading_text = heading.get_text(" ", strip=True)
            if heading_text:
                heading.replace_with(f"\n\n{'#' * level} {heading_text}\n\n")
            else:
                heading.decompose()

    for block_name in ("p", "li", "blockquote", "pre", "tr", "section", "article"):
        for tag in soup.find_all(block_name):
            tag.insert_before("\n\n")
            tag.insert_after("\n\n")

    container = soup.find("article") or soup.find("main") or soup.body or soup
    return normalize_text(container.get_text())


def _strip_repeated_headers_footers(pages: list[list[str]]) -> list[list[str]]:
    """Remove header/footer lines repeated on >= 50% of pages (when >= 3 pages)."""
    num_pages = len(pages)
    if num_pages < 3:
        return pages

    threshold = num_pages / 2
    first_counts: Counter[str] = Counter()
    last_counts: Counter[str] = Counter()

    for lines in pages:
        non_empty = [ln.strip() for ln in lines if ln.strip()]
        if non_empty:
            first_counts[non_empty[0]] += 1
            last_counts[non_empty[-1]] += 1

    repeated_headers = {line for line, count in first_counts.items() if count >= threshold}
    repeated_footers = {line for line, count in last_counts.items() if count >= threshold}

    cleaned_pages: list[list[str]] = []
    for lines in pages:
        page_lines = list(lines)

        # Strip first non-empty line if it matches a repeated header.
        for idx, ln in enumerate(page_lines):
            if ln.strip():
                if ln.strip() in repeated_headers:
                    page_lines.pop(idx)
                break

        # Strip last non-empty line if it matches a repeated footer.
        for idx in range(len(page_lines) - 1, -1, -1):
            if page_lines[idx].strip():
                if page_lines[idx].strip() in repeated_footers:
                    page_lines.pop(idx)
                break

        cleaned_pages.append(page_lines)

    return cleaned_pages


def load_pdf(path: Path) -> str:
    """Load a PDF via PyMuPDF, stripping repeated headers/footers, page numbers, and hyphens."""
    pages_lines: list[list[str]] = []
    with pymupdf.open(path) as pdf:
        for page in pdf:
            raw_page = page.get_text("text")
            raw_page = raw_page.replace("\r\n", "\n").replace("\r", "\n")
            lines = [ln.rstrip() for ln in raw_page.split("\n")]
            pages_lines.append(lines)

    pages_lines = _strip_repeated_headers_footers(pages_lines)

    cleaned_pages: list[str] = []
    for lines in pages_lines:
        filtered = [ln for ln in lines if not _PAGE_NUMBER_RE.match(ln)]
        page_text = "\n".join(filtered)
        page_text = _HYPHEN_BREAK_RE.sub(r"\1\2", page_text)
        if page_text.strip():
            cleaned_pages.append(page_text.strip())

    return normalize_text("\n\n".join(cleaned_pages))


def _coerce_date(value: Any) -> date | None:
    """Convert a front matter date/datetime/ISO string into a `date` if possible."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def load_document(entry: ManifestEntry, raw_dir: Path) -> Document:
    """Load and normalize a single document described by a ManifestEntry."""
    file_path = raw_dir / entry.local_path
    title = entry.title
    published_date = entry.published_date
    year = entry.year

    if entry.format == "markdown":
        text, meta = load_markdown(file_path)
        if not title and isinstance(meta.get("title"), str):
            title = meta["title"].strip()
        if published_date is None and "date" in meta:
            published_date = _coerce_date(meta["date"])
        if year is None and published_date is not None:
            year = published_date.year
    elif entry.format == "html":
        text = load_html(file_path)
    elif entry.format == "pdf":
        text = load_pdf(file_path)
    else:
        raise ValueError(f"Unsupported document format: {entry.format}")

    return Document(
        doc_id=entry.doc_id,
        expert_id=entry.expert_id,
        title=title,
        text=text,
        format=entry.format,
        source_url=entry.source_url,
        published_date=published_date,
        year=year,
    )


def load_manifest(manifest_path: Path) -> list[ManifestEntry]:
    """Read a JSONL manifest file into a list of ManifestEntry objects."""
    entries: list[ManifestEntry] = []
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        entries.append(ManifestEntry.model_validate_json(stripped))
    return entries


def load_expert_documents(raw_expert_dir: Path) -> list[Document]:
    """Load all documents listed in `<raw_expert_dir>/manifest.jsonl`."""
    manifest_path = raw_expert_dir / "manifest.jsonl"
    entries = load_manifest(manifest_path)
    docs: list[Document] = []
    for entry in entries:
        logger.debug("Loading %s (%s)", entry.doc_id, entry.format)
        docs.append(load_document(entry, raw_expert_dir))
    return docs
