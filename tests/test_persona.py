"""Contract tests for persona schema/loader (task T06). See experts/_template.yaml."""

import shutil

import pytest
import yaml


def _load():
    from persona_llm.persona.loader import load_persona

    return load_persona


def test_valid_persona_loads(persona_path):
    p = _load()(persona_path)
    assert p.expert_id == "test_expert"
    assert p.display_name == "Test Expert"
    assert p.refusal_message.startswith("I have never")
    assert p.voice.signature_phrases[0].source_doc_id == "doc_a"
    assert p.few_shots[0].question == "Why be patient?"
    assert len(p.reasoning_framework) == 2


def _write_variant(tmp_path, persona_path, **changes):
    data = yaml.safe_load(persona_path.read_text(encoding="utf-8"))
    for key, value in changes.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    out = tmp_path / "persona.yaml"
    out.write_text(yaml.safe_dump(data), encoding="utf-8")
    return out


def test_missing_expert_id_raises(tmp_path, persona_path):
    path = _write_variant(tmp_path, persona_path, expert_id=None)
    with pytest.raises(ValueError):
        _load()(path)


@pytest.mark.parametrize("bad_id", ["Warren Buffett", "warren-buffett!", "", "UPPER"])
def test_invalid_expert_id_raises(tmp_path, persona_path, bad_id):
    path = _write_variant(tmp_path, persona_path, expert_id=bad_id)
    with pytest.raises(ValueError):
        _load()(path)


def test_empty_refusal_message_raises(tmp_path, persona_path):
    path = _write_variant(tmp_path, persona_path, refusal_message="  ")
    with pytest.raises(ValueError):
        _load()(path)


def test_empty_reasoning_framework_raises(tmp_path, persona_path):
    path = _write_variant(tmp_path, persona_path, reasoning_framework=[])
    with pytest.raises(ValueError):
        _load()(path)


def test_few_shots_default_to_empty(tmp_path, persona_path):
    path = _write_variant(tmp_path, persona_path, few_shots=None)
    assert _load()(path).few_shots == []


def test_all_expert_files_load_and_match_filename(root):
    load = _load()
    files = sorted((root / "experts").glob("*.yaml"))
    assert files, "experts/ must contain persona files"
    for f in files:
        persona = load(f)
        if not f.stem.startswith("_"):
            assert persona.expert_id == f.stem


def test_unknown_field_is_rejected(tmp_path, persona_path):
    """Typos in YAML keys must not be silently ignored (use extra='forbid')."""
    path = _write_variant(tmp_path, persona_path, refusal_mesage="typo")
    with pytest.raises(ValueError):
        _load()(path)


def test_loader_accepts_str_path(tmp_path, persona_path):
    dst = tmp_path / "copy.yaml"
    shutil.copy(persona_path, dst)
    assert _load()(str(dst)).expert_id == "test_expert"
