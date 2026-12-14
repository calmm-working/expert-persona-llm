"""Unit tests for ingestion.loaders (task T02) using local fixtures only."""

from pathlib import Path

import pymupdf

from persona_llm.ingestion.loaders import (
    ManifestEntry,
    load_document,
    load_expert_documents,
    load_html,
    load_markdown,
    load_pdf,
    normalize_text,
)


def _create_sample_pdf(path: Path) -> Path:
    """Create a 4-page PDF with repeated headers/footers, page numbers, and hyphenation."""
    doc = pymupdf.open()
    pages = [
        (
            "BERKSHIRE HATHAWAY INC.\n\n"
            "Our busi-\nness grew steadily this year.\n\n"
            "1\nConfidential Footer"
        ),
        (
            "BERKSHIRE HATHAWAY INC.\n\n"
            "Float is money we hold but do not own.\n\n"
            "2\nConfidential Footer"
        ),
        (
            "BERKSHIRE HATHAWAY INC.\n\n"
            "Long-term com-\npounding rewards patience.\n\n"
            "3\nConfidential Footer"
        ),
        (
            "BERKSHIRE HATHAWAY INC.\n\n"
            "Intrinsic value is what matters.\n\n"
            "- 4 -\nConfidential Footer"
        ),
    ]
    for content in pages:
        page = doc.new_page()
        page.insert_text((72, 72), content, fontsize=11)
    doc.save(path)
    doc.close()
    return path


def test_normalize_text_nfkc_newlines_and_whitespace() -> None:
    """normalize_text applies NFKC, Unix newlines, and collapses excessive whitespace."""
    raw = "ﬁnance   is\r\n\r\n\r\n  important.\t\tEnd  "
    assert normalize_text(raw) == "finance is\n\n  important. End"


def test_load_markdown_strips_frontmatter_replaces_images_keeps_code(fixtures_dir: Path) -> None:
    """Markdown loader strips front matter, replaces images with alt text, and preserves code."""
    text, meta = load_markdown(fixtures_dir / "raw" / "files" / "sample_md.md")
    assert meta["title"] == "Sample ML Systems Post"
    assert "---" not in text
    assert "# Introduction" in text
    assert "Building ML systems requires careful evaluation." in text
    assert "Architecture diagram" in text
    assert "https://example.com/arch.png" not in text
    assert "```python\ndef score(x):\n    return x * 2\n```" in text


def test_load_html_removes_script_style_nav_and_keeps_headings(fixtures_dir: Path) -> None:
    """HTML loader drops script/style/nav while retaining headings and paragraph text."""
    text = load_html(fixtures_dir / "raw" / "files" / "sample_html.html")
    assert "ignore me" not in text
    assert "color: black" not in text
    assert "Home" not in text
    assert "# Annual Letter 1995" in text
    assert "Our insurance float grew substantially this year." in text
    assert "## Investments" in text
    assert "We prefer wonderful businesses at fair prices." in text


def test_load_pdf_removes_repeated_headers_footers_page_numbers_and_joins_hyphens(
    tmp_path: Path,
) -> None:
    """PDF loader strips repeated headers/footers, standalone page numbers, and hyphen breaks."""
    pdf_path = _create_sample_pdf(tmp_path / "sample.pdf")
    text = load_pdf(pdf_path)

    assert "BERKSHIRE HATHAWAY INC." not in text
    assert "Confidential Footer" not in text
    assert "\n1\n" not in text
    assert "- 4 -" not in text
    assert "business grew steadily" in text
    assert "compounding rewards patience" in text
    assert "Intrinsic value is what matters." in text


def test_load_expert_documents_from_manifest(fixtures_dir: Path) -> None:
    """load_expert_documents loads all manifest entries and fills frontmatter metadata."""
    docs = load_expert_documents(fixtures_dir / "raw")
    assert len(docs) == 2

    md_doc = next(d for d in docs if d.doc_id == "sample_md")
    assert md_doc.title == "Sample ML Systems Post"
    assert md_doc.year == 2024
    assert md_doc.format == "markdown"

    html_doc = next(d for d in docs if d.doc_id == "sample_html")
    assert html_doc.title == "Annual Letter 1995"
    assert html_doc.year == 1995
    assert html_doc.format == "html"


def test_load_document_pdf(tmp_path: Path) -> None:
    """load_document dispatches PDF entries cleanly."""
    files_dir = tmp_path / "files"
    files_dir.mkdir()
    _create_sample_pdf(files_dir / "wb_sample.pdf")
    entry = ManifestEntry(
        doc_id="wb_sample",
        expert_id="warren_buffett",
        title="Sample PDF",
        source_url="https://example.com/sample.pdf",
        local_path="files/wb_sample.pdf",
        format="pdf",
        year=2020,
    )
    doc = load_document(entry, tmp_path)
    assert doc.doc_id == "wb_sample"
    assert "business grew steadily" in doc.text
