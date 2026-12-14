"""Generality tests proving a brand-new expert works via config + data only (task T18)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from persona_llm.api.app import create_app
from persona_llm.ingestion.cli import ingest_expert
from persona_llm.knowledge.chroma_store import ChromaStore
from persona_llm.knowledge.cli import index_expert
from persona_llm.llm.fake import FakeEmbedder, FakeLLM
from persona_llm.persona.loader import load_persona
from persona_llm.persona.schema import PersonaConfig
from persona_llm.pipeline import ExpertChat

_FORBIDDEN_EXPERT_NAMES = ("chip_huyen", "warren_buffett")


def _seed_synthetic_expert(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Create a brand-new synthetic expert (YAML + 3 raw fixture documents) in tmp_path."""
    expert_id = "ada_analytical_demo"

    experts_dir = tmp_path / "experts"
    experts_dir.mkdir(parents=True)
    persona_file = experts_dir / f"{expert_id}.yaml"
    persona_file.write_text(
        f"""
expert_id: {expert_id}
display_name: Ada Analytical
status: reviewed
language: en
domain_description: Mechanical computation, symbolic algorithms, and analytical engines.
in_scope_topics:
  - analytical engines
  - symbolic algorithms
  - punch card programming
out_of_scope_examples:
  - modern cryptocurrency trading
voice:
  tone:
    - precise
    - imaginative
  signature_phrases:
    - text: "The Analytical Engine weaves algebraical patterns."
      source_doc_id: ada_1843_notes
  avoid:
    - vague hype
reasoning_framework:
  - Separate mechanical execution from symbolic representation.
  - Verify step-by-step recurrence relations before generalizing.
answer_rules:
  - Cite the exact passage supporting each algorithmic claim.
refusal_message: "That subject lies outside my notes on analytical engines."
few_shots:
  - question: "Can a calculating engine manipulate symbols beyond numbers?"
    answer: "Yes, any domain whose relations follow formal rules can be represented symbolically."
    source_doc_id: ada_1843_notes
""".strip()
        + "\n",
        encoding="utf-8",
    )

    raw_dir = tmp_path / "data" / "raw" / expert_id
    files_dir = raw_dir / "files"
    files_dir.mkdir(parents=True)

    doc1_path = files_dir / "notes_1843.md"
    doc1_path.write_text(
        "# Notes on the Analytical Engine\n\n"
        "The Analytical Engine weaves algebraical patterns just as the Jacquard loom weaves "
        "flowers and leaves. By encoding operations on punched cards, the engine separates "
        "instructions from numerical storage and executes repeatable sequences with precision. "
        "Any symbol whose mutual relations obey formal science can be manipulated mechanically.",
        encoding="utf-8",
    )

    doc2_path = files_dir / "bernoulli_1844.md"
    doc2_path.write_text(
        "# Computing Bernoulli Numbers\n\n"
        "A carefully structured table of operations allows the engine to compute Bernoulli "
        "numbers iteratively without human intervention during the loop. Tracking working "
        "variables and result columns separately prevents accidental overwriting of intermediate "
        "values across long recurrence chains in mechanical computation.",
        encoding="utf-8",
    )

    doc3_path = files_dir / "limits_1845.html"
    doc3_path.write_text(
        "<html><body><article><h1>Limits of Mechanical Engines</h1>"
        "<p>The Analytical Engine has no pretensions whatever to originate anything. "
        "It can do whatever we know how to order it to perform. Its true province is to "
        "assist us in making available what we are already acquainted with, executing complex "
        "symbolic plans faster and more reliably than unaided calculation.</p>"
        "</article></body></html>",
        encoding="utf-8",
    )

    manifest_entries = [
        {
            "doc_id": "ada_1843_notes",
            "expert_id": expert_id,
            "title": "Notes on the Analytical Engine",
            "format": "markdown",
            "source_url": "https://example.org/ada/1843",
            "local_path": "files/notes_1843.md",
            "published_date": "1843-10-01",
            "year": 1843,
        },
        {
            "doc_id": "ada_1844_bernoulli",
            "expert_id": expert_id,
            "title": "Computing Bernoulli Numbers",
            "format": "markdown",
            "source_url": "https://example.org/ada/1844",
            "local_path": "files/bernoulli_1844.md",
            "published_date": "1844-05-15",
            "year": 1844,
        },
        {
            "doc_id": "ada_1845_limits",
            "expert_id": expert_id,
            "title": "Limits of Mechanical Engines",
            "format": "html",
            "source_url": "https://example.org/ada/1845",
            "local_path": "files/limits_1845.html",
            "published_date": "1845-03-20",
            "year": 1845,
        },
    ]
    (raw_dir / "manifest.jsonl").write_text(
        "\n".join(json.dumps(e) for e in manifest_entries) + "\n",
        encoding="utf-8",
    )

    return experts_dir, persona_file, tmp_path / "data"


def test_new_expert_works_end_to_end_without_code_changes(tmp_path):
    experts_dir, persona_file, data_dir = _seed_synthetic_expert(tmp_path)
    expert_id = "ada_analytical_demo"
    index_dir = tmp_path / "index"

    # 1. Ingest (load -> validate -> chunk -> report)
    ingest_stats = ingest_expert(expert_id, data_dir=data_dir)
    assert ingest_stats.raw_docs == 3
    assert ingest_stats.valid_docs == 3
    assert ingest_stats.total_chunks >= 3
    assert (data_dir / "reports" / f"validation_{expert_id}.md").exists()

    # 2. Index into Chroma with FakeEmbedder
    embedder = FakeEmbedder()
    index_stats = index_expert(
        expert_id=expert_id,
        config_path=None,
        data_dir=data_dir,
        index_dir=index_dir,
        embedder=embedder,
    )
    assert index_stats.chunks_indexed == ingest_stats.total_chunks
    assert index_stats.total_expert_chunks == ingest_stats.total_chunks

    # 3. Ask via ExpertChat (in-scope with verbatim citation + year filter + refusal)
    persona = load_persona(persona_file)
    store = ChromaStore(persist_dir=index_stats.index_dir, embedder=embedder)
    llm = FakeLLM(
        responses=[
            json.dumps(
                {
                    "answer": (
                        "The Analytical Engine weaves algebraical patterns using punched cards."
                    ),
                    "citations": [
                        {
                            "chunk_id": "ada_1843_notes::0000",
                            "quote": "The Analytical Engine weaves algebraical patterns",
                        }
                    ],
                    "refused": False,
                    "refusal_reason": None,
                }
            ),
            json.dumps(
                {
                    "answer": "It cannot originate anything on its own.",
                    "citations": [
                        {
                            "chunk_id": "ada_1845_limits::0000",
                            "quote": "no pretensions whatever to originate anything",
                        }
                    ],
                    "refused": False,
                    "refusal_reason": None,
                }
            ),
        ]
    )
    chat = ExpertChat(persona=persona, store=store, llm=llm, k=3, min_score=0.05)

    res1 = chat.ask("How does the Analytical Engine weave algebraical patterns?")
    assert res1.refused is False
    assert [c.chunk_id for c in res1.citations] == ["ada_1843_notes::0000"]

    res_year = chat.ask("Can the engine originate anything?", year=1845)
    assert res_year.refused is False
    assert [c.chunk_id for c in res_year.citations] == ["ada_1845_limits::0000"]

    res_missing_year = chat.ask("What happened in 1999?", year=1999)
    assert res_missing_year.refused is True
    assert "outside my notes" in res_missing_year.answer

    # 4. API automatically discovers the new expert from experts_dir
    def _factory(p: PersonaConfig) -> ExpertChat:
        return chat

    client = TestClient(create_app(experts_dir=experts_dir, chat_factory=_factory))
    experts_resp = client.get("/experts")
    assert experts_resp.status_code == 200
    assert [e["expert_id"] for e in experts_resp.json()] == [expert_id]


def test_src_contains_no_hardcoded_demo_experts(root):
    src_dir = root / "src"
    offenders: list[str] = []
    for py_file in sorted(src_dir.rglob("*.py")):
        content = py_file.read_text(encoding="utf-8").lower()
        for name in _FORBIDDEN_EXPERT_NAMES:
            if name in content:
                offenders.append(f"{py_file.relative_to(root)} contains '{name}'")
    assert not offenders, "Hardcoded demo expert identifiers found in src/:\n" + "\n".join(
        offenders
    )
