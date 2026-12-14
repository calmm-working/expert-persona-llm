"""Contract tests for ingestion.chunker (task T03). See docs/DATA_SPEC.md section 5."""


def _api():
    from persona_llm.ingestion.chunker import chunk_document
    from persona_llm.ingestion.models import Document

    return Document, chunk_document


def _para(i: int, n_words: int = 40) -> str:
    return " ".join(f"p{i}w{j}" for j in range(n_words)) + "."


def _doc(Document, text: str, fmt: str = "markdown"):
    return Document(
        doc_id="ch_2023_test-post",
        expert_id="chip_huyen",
        title="Test post",
        text=text,
        format=fmt,
        source_url="https://example.com/post",
        year=2023,
    )


LONG_TEXT = "\n\n".join(_para(i) for i in range(30))


def test_short_document_gives_single_chunk():
    Document, chunk = _api()
    chunks = chunk(_doc(Document, _para(0)), max_chars=1500, overlap_chars=200)
    assert len(chunks) == 1
    assert chunks[0].chunk_id == "ch_2023_test-post::0000"


def test_chunk_ids_are_sequential_and_deterministic():
    Document, chunk = _api()
    doc = _doc(Document, LONG_TEXT)
    a = chunk(doc, max_chars=800, overlap_chars=100)
    b = chunk(doc, max_chars=800, overlap_chars=100)
    assert len(a) > 1
    assert [c.chunk_id for c in a] == [f"ch_2023_test-post::{i:04d}" for i in range(len(a))]
    assert [c.model_dump() for c in a] == [c.model_dump() for c in b]


def test_chunks_respect_max_chars_and_are_not_empty():
    Document, chunk = _api()
    for c in chunk(_doc(Document, LONG_TEXT), max_chars=800, overlap_chars=100):
        assert 0 < len(c.text) <= 800
        assert c.text.strip()


def test_long_paragraph_without_blank_lines_is_split():
    Document, chunk = _api()
    sentences = " ".join(f"Sentence number {i} talks about systems." for i in range(200))
    chunks = chunk(_doc(Document, sentences), max_chars=500, overlap_chars=50)
    assert len(chunks) > 1
    assert all(len(c.text) <= 500 for c in chunks)


def test_all_paragraphs_are_covered():
    Document, chunk = _api()
    joined = "\n".join(c.text for c in chunk(_doc(Document, LONG_TEXT), 800, 100))
    for i in range(30):
        assert f"p{i}w0 " in joined


def test_metadata_is_inherited():
    Document, chunk = _api()
    for c in chunk(_doc(Document, LONG_TEXT), max_chars=800, overlap_chars=100):
        assert c.doc_id == "ch_2023_test-post"
        assert c.expert_id == "chip_huyen"
        assert c.title == "Test post"
        assert c.source_url == "https://example.com/post"
        assert c.year == 2023


def test_markdown_section_is_nearest_heading():
    Document, chunk = _api()
    text = "\n\n".join(
        ["# Intro", _para(1), _para(2), "## Evaluation", "evalmarker " + _para(3), _para(4)]
    )
    chunks = chunk(_doc(Document, text), max_chars=300, overlap_chars=0)
    target = [c for c in chunks if "evalmarker" in c.text]
    assert target
    assert all(c.section == "Evaluation" for c in target)


def test_overlap_repeats_some_text():
    Document, chunk = _api()
    doc = _doc(Document, LONG_TEXT)
    no_overlap = sum(len(c.text) for c in chunk(doc, max_chars=800, overlap_chars=0))
    with_overlap = sum(len(c.text) for c in chunk(doc, max_chars=800, overlap_chars=200))
    assert with_overlap > no_overlap
