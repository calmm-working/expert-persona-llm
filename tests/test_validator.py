"""Contract tests for ingestion.validator (task T01). See docs/DATA_SPEC.md section 4."""

LONG = "Berkshire's insurance float grew again this year, and we were pleased. " * 6


def _api():
    from persona_llm.ingestion.models import Document
    from persona_llm.ingestion.validator import validate_documents

    return Document, validate_documents


def _doc(Document, **kw):
    base = {
        "doc_id": "wb_letter_2008",
        "expert_id": "warren_buffett",
        "title": "Letter 2008",
        "text": LONG,
        "format": "pdf",
        "source_url": "https://example.com/2008.pdf",
        "year": 2008,
    }
    base.update(kw)
    return Document(**base)


def _codes(report, doc_id):
    return {i.code for i in report.issues if i.doc_id == doc_id}


def _valid_ids(report):
    return [d.doc_id for d in report.valid]


def test_clean_document_is_valid_without_issues():
    Document, validate = _api()
    report = validate([_doc(Document)], expert_id="warren_buffett")
    assert _valid_ids(report) == ["wb_letter_2008"]
    assert report.issues == []


def test_empty_text_is_error_and_excluded():
    Document, validate = _api()
    report = validate([_doc(Document, text="   \n ")], expert_id="warren_buffett")
    assert "EMPTY_TEXT" in _codes(report, "wb_letter_2008")
    assert report.valid == []


def test_too_short_is_error_and_excluded():
    Document, validate = _api()
    report = validate(
        [_doc(Document, text="Too short.")], expert_id="warren_buffett", min_chars=200
    )
    assert "TOO_SHORT" in _codes(report, "wb_letter_2008")
    assert report.valid == []


def test_duplicate_id_keeps_first_only():
    Document, validate = _api()
    first = _doc(Document, text=LONG + " first")
    second = _doc(Document, text=LONG + " second")
    report = validate([first, second], expert_id="warren_buffett")
    assert "DUPLICATE_ID" in _codes(report, "wb_letter_2008")
    assert len(report.valid) == 1
    assert report.valid[0].text.endswith("first")


def test_duplicate_text_ignores_case_and_whitespace():
    Document, validate = _api()
    a = _doc(Document, doc_id="wb_letter_2008")
    b = _doc(
        Document, doc_id="wb_letter_2009", year=2009, text="  " + LONG.upper().replace(" ", "  ")
    )
    report = validate([a, b], expert_id="warren_buffett")
    assert "DUPLICATE_TEXT" in _codes(report, "wb_letter_2009")
    assert _valid_ids(report) == ["wb_letter_2008"]


def test_missing_metadata_is_warning_and_kept():
    Document, validate = _api()
    report = validate([_doc(Document, year=None)], expert_id="warren_buffett")
    issues = [i for i in report.issues if i.code == "MISSING_METADATA"]
    assert issues and all(i.severity == "warning" for i in issues)
    assert _valid_ids(report) == ["wb_letter_2008"]


def test_encoding_artifacts_are_warnings_and_kept():
    Document, validate = _api()
    docs = [
        _doc(Document, doc_id="d1", text=LONG + " broken \ufffd char"),
        _doc(Document, doc_id="d2", text=LONG + " itâ€™s mojibake"),
    ]
    report = validate(docs, expert_id="warren_buffett")
    assert "ENCODING_ARTIFACT" in _codes(report, "d1")
    assert "ENCODING_ARTIFACT" in _codes(report, "d2")
    assert set(_valid_ids(report)) == {"d1", "d2"}


def test_expert_mismatch_is_error():
    Document, validate = _api()
    report = validate([_doc(Document, expert_id="chip_huyen")], expert_id="warren_buffett")
    assert "EXPERT_MISMATCH" in _codes(report, "wb_letter_2008")
    assert report.valid == []


def test_report_markdown_lists_issue_codes():
    Document, validate = _api()
    docs = [_doc(Document, doc_id="ok"), _doc(Document, doc_id="bad", text="")]
    md = validate(docs, expert_id="warren_buffett").to_markdown()
    assert "EMPTY_TEXT" in md
    assert "bad" in md
