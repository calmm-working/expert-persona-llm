"""Contract tests for generation.guardrails (task T08). See docs/ARCHITECTURE.md section 4."""


def _api():
    from persona_llm.generation.guardrails import invalid_citations, should_refuse
    from persona_llm.generation.models import Citation, ExpertAnswer
    from persona_llm.knowledge.base import RetrievedChunk

    return should_refuse, invalid_citations, Citation, ExpertAnswer, RetrievedChunk


def test_refuse_when_nothing_retrieved():
    should_refuse, *_ = _api()
    assert should_refuse([], min_score=0.3) is True


def test_refuse_when_best_score_below_threshold(make_chunk):
    should_refuse, _, _, _, RC = _api()
    retrieved = [
        RC(chunk=make_chunk("a::0000"), score=0.1),
        RC(chunk=make_chunk("a::0001"), score=0.2),
    ]
    assert should_refuse(retrieved, min_score=0.3) is True


def test_uses_max_score_even_if_unsorted(make_chunk):
    should_refuse, _, _, _, RC = _api()
    retrieved = [
        RC(chunk=make_chunk("a::0000"), score=0.1),
        RC(chunk=make_chunk("a::0001"), score=0.9),
    ]
    assert should_refuse(retrieved, min_score=0.3) is False


def test_valid_citation_tolerates_case_and_whitespace(make_chunk):
    _, invalid_citations, Citation, ExpertAnswer, RC = _api()
    chunk = make_chunk("a::0000", text="Our float  grew\nsubstantially this year.")
    answer = ExpertAnswer(
        answer="Float grew.",
        citations=[Citation(chunk_id="a::0000", quote="our FLOAT grew substantially")],
    )
    assert invalid_citations(answer, [RC(chunk=chunk, score=0.9)]) == []


def test_citation_to_unretrieved_chunk_is_invalid(make_chunk):
    _, invalid_citations, Citation, ExpertAnswer, RC = _api()
    chunk = make_chunk("a::0000", text="Our float grew.")
    answer = ExpertAnswer(answer="x", citations=[Citation(chunk_id="zzz::0001", quote="float")])
    assert invalid_citations(answer, [RC(chunk=chunk, score=0.9)]) == ["zzz::0001"]


def test_fabricated_quote_is_invalid(make_chunk):
    _, invalid_citations, Citation, ExpertAnswer, RC = _api()
    chunk = make_chunk("a::0000", text="Our float grew.")
    answer = ExpertAnswer(
        answer="x", citations=[Citation(chunk_id="a::0000", quote="we sold all our airline stocks")]
    )
    assert invalid_citations(answer, [RC(chunk=chunk, score=0.9)]) == ["a::0000"]


def test_full_persona_prompt_includes_all_persona_sections():
    from persona_llm.generation.prompt_builder import build_system_prompt
    from persona_llm.persona.schema import FewShot, PersonaConfig, SignaturePhrase, VoiceConfig

    persona = PersonaConfig(
        expert_id="demo_expert",
        display_name="Demo Expert",
        domain_description="Systems engineering.",
        in_scope_topics=["distributed systems"],
        out_of_scope_examples=["gardening advice"],
        voice=VoiceConfig(
            tone=["concise"],
            signature_phrases=[SignaturePhrase(text="measure twice", source_doc_id="d1")],
            avoid=["hype"],
        ),
        reasoning_framework=["Check latency budget first."],
        answer_rules=["Cite benchmarks."],
        refusal_message="Outside my area.",
        few_shots=[
            FewShot(question="Why cache?", answer="To cut tail latency.", source_doc_id="d1")
        ],
    )

    minimal = build_system_prompt(persona, mode="minimal")
    full = build_system_prompt(persona, mode="full")

    assert "measure twice" not in minimal
    assert "gardening advice" in full
    assert "measure twice" in full
    assert "Check latency budget first." in full
    assert "Why cache?" in full
    assert "Outside my area." in full


def test_tune_min_score_picks_threshold_within_false_refusal_cap():
    from persona_llm.generation.guardrails import tune_min_score

    samples = [
        (0.12, True),
        (0.24, True),
        (0.31, True),
        (0.55, False),
        (0.68, False),
        (0.82, False),
    ]
    best = tune_min_score(samples, max_false_refusal=0.10)
    assert best.trap_refusal_rate == 1.0
    assert best.false_refusal_rate == 0.0
    assert 0.35 <= best.min_score <= 0.55


def test_dev_set_is_valid_and_disjoint_from_golden_set():
    from pathlib import Path

    from persona_llm.evaluation.schema import load_golden_set

    dev_items = load_golden_set(Path("eval/dev_set.jsonl"), allow_todo=False)
    golden_items = load_golden_set(Path("eval/golden_set.jsonl"), allow_todo=False)

    assert len(dev_items) >= 12
    assert any(item.must_refuse for item in dev_items)
    assert any(not item.must_refuse for item in dev_items)

    golden_questions = {item.question.strip().lower() for item in golden_items}
    dev_questions = {item.question.strip().lower() for item in dev_items}
    assert dev_questions.isdisjoint(golden_questions)
