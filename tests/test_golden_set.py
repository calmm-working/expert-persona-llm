"""Contract tests for evaluation.schema (task T09). See eval/README.md.

`load_golden_set(path, allow_todo=False)` returns list[GoldenItem] and raises ValueError when:
- a line is not valid JSON / does not match the schema,
- ids are duplicated,
- must_refuse != category.startswith("trap_"),
- a factual/reasoning/temporal item has no reference_answer,
- a temporal item has no expected_year (unless it is still a TODO placeholder),
- allow_todo is False and any string field contains "TODO".
"""

import json

import pytest


def _api():
    from persona_llm.evaluation.schema import load_golden_set

    return load_golden_set


def _item(**kw):
    base = {
        "id": "x-f-01",
        "expert_id": "warren_buffett",
        "category": "factual",
        "question": "What is float?",
        "reference_answer": "Money held before claims are paid.",
        "expected_sources": ["wb_letter_1995"],
        "expected_year": None,
        "must_refuse": False,
        "smoke": False,
        "notes": "",
    }
    base.update(kw)
    return base


def _write(tmp_path, items):
    path = tmp_path / "golden.jsonl"
    path.write_text("\n".join(json.dumps(i) for i in items) + "\n", encoding="utf-8")
    return path


def test_repository_golden_set_matches_schema(root):
    items = _api()(root / "eval" / "golden_set.jsonl", allow_todo=True)
    assert len(items) >= 40
    experts = {p.stem for p in (root / "experts").glob("*.yaml") if not p.stem.startswith("_")}
    assert {i.expert_id for i in items} <= experts
    assert any(i.smoke for i in items)


def test_valid_file_loads(tmp_path):
    items = _api()(_write(tmp_path, [_item()]))
    assert items[0].id == "x-f-01"


def test_todo_rejected_unless_allowed(tmp_path):
    path = _write(tmp_path, [_item(question="TODO: write a factual question")])
    with pytest.raises(ValueError):
        _api()(path)
    assert len(_api()(path, allow_todo=True)) == 1


def test_duplicate_ids_rejected(tmp_path):
    with pytest.raises(ValueError):
        _api()(_write(tmp_path, [_item(), _item()]))


def test_must_refuse_consistency(tmp_path):
    bad = _item(category="trap_out_of_domain", reference_answer=None, must_refuse=False)
    with pytest.raises(ValueError):
        _api()(_write(tmp_path, [bad]))


def test_factual_requires_reference_answer(tmp_path):
    with pytest.raises(ValueError):
        _api()(_write(tmp_path, [_item(reference_answer=None)]))


def test_temporal_requires_year(tmp_path):
    with pytest.raises(ValueError):
        _api()(_write(tmp_path, [_item(category="temporal", expected_year=None)]))


def test_unknown_category_rejected(tmp_path):
    with pytest.raises(ValueError):
        _api()(_write(tmp_path, [_item(category="trivia")]))
