"""Contract tests for knowledge.memory_store.InMemoryStore (task T07).

InMemoryStore is a dependency-free store used by unit tests: score = fraction of query terms
(lowercased, alphanumeric tokens) that appear in the chunk, so scores are in [0, 1].
"""


def _store():
    from persona_llm.knowledge.memory_store import InMemoryStore

    return InMemoryStore()


def _seed(store, make_chunk):
    store.add(
        [
            make_chunk(
                "a::0000", "insurance float funds our investments", expert_id="e1", year=1990
            ),
            make_chunk("a::0001", "float from insurance keeps growing", expert_id="e1", year=2008),
            make_chunk("b::0000", "gardening needs patience and water", expert_id="e1", year=2008),
            make_chunk("c::0000", "insurance float in another expert", expert_id="e2", year=2008),
        ]
    )
    return store


def test_search_filters_by_expert(make_chunk):
    store = _seed(_store(), make_chunk)
    results = store.search("insurance float", expert_id="e1", k=10)
    assert results
    assert all(r.chunk.expert_id == "e1" for r in results)


def test_search_filters_by_year(make_chunk):
    store = _seed(_store(), make_chunk)
    results = store.search("insurance float", expert_id="e1", k=10, year=2008)
    assert [r.chunk.chunk_id for r in results if r.score > 0] == ["a::0001"]


def test_scores_normalised_and_sorted(make_chunk):
    store = _seed(_store(), make_chunk)
    results = store.search("insurance float patience", expert_id="e1", k=10)
    scores = [r.score for r in results]
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert scores == sorted(scores, reverse=True)


def test_k_is_respected(make_chunk):
    store = _seed(_store(), make_chunk)
    assert len(store.search("insurance float patience", expert_id="e1", k=1)) == 1


def test_irrelevant_query_has_no_positive_score(make_chunk):
    store = _seed(_store(), make_chunk)
    results = store.search("kubernetes autoscaling", expert_id="e1", k=5)
    assert all(r.score == 0 for r in results)


# --- ChromaStore tests (FakeEmbedder + tmp_path) ---


def _chroma_store(tmp_path):
    from persona_llm.knowledge.chroma_store import ChromaStore
    from persona_llm.llm.fake import FakeEmbedder

    return ChromaStore(persist_dir=tmp_path / "chroma", embedder=FakeEmbedder())


def test_chroma_filters_by_expert_and_year(tmp_path, make_chunk):
    store = _seed(_chroma_store(tmp_path), make_chunk)

    e1_results = store.search("insurance float", expert_id="e1", k=10)
    assert e1_results
    assert all(r.chunk.expert_id == "e1" for r in e1_results)

    y2008_results = store.search("insurance float", expert_id="e1", k=10, year=2008)
    assert y2008_results
    assert all(r.chunk.expert_id == "e1" and r.chunk.year == 2008 for r in y2008_results)
    assert y2008_results[0].chunk.chunk_id == "a::0001"


def test_chroma_scores_normalised_sorted_and_k_respected(tmp_path, make_chunk):
    store = _seed(_chroma_store(tmp_path), make_chunk)

    results = store.search("insurance float", expert_id="e1", k=10)
    scores = [r.score for r in results]
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert scores == sorted(scores, reverse=True)
    assert len(store.search("insurance float", expert_id="e1", k=1)) == 1


def test_chroma_persists_and_handles_empty_filters(tmp_path, make_chunk):
    from persona_llm.knowledge.chroma_store import ChromaStore
    from persona_llm.llm.fake import FakeEmbedder

    persist_dir = tmp_path / "chroma_persist"
    store1 = ChromaStore(persist_dir=persist_dir, embedder=FakeEmbedder())
    _seed(store1, make_chunk)
    assert store1.count() == 4
    assert store1.count(expert_id="e1") == 3

    # Re-open from disk and verify data persisted cleanly
    store2 = ChromaStore(persist_dir=persist_dir, embedder=FakeEmbedder())
    assert store2.count(expert_id="e1") == 3
    assert store2.search("insurance float", expert_id="nonexistent", k=5) == []
    assert store2.search("insurance float", expert_id="e1", k=5, year=1950) == []


def test_index_expert_cli_with_fake_embedder(tmp_path, make_chunk):
    from persona_llm.knowledge.chroma_store import ChromaStore
    from persona_llm.knowledge.cli import index_expert
    from persona_llm.llm.fake import FakeEmbedder

    processed_dir = tmp_path / "data" / "processed" / "e1"
    processed_dir.mkdir(parents=True)
    chunks = [
        make_chunk("a::0000", "insurance float funds our investments", expert_id="e1", year=1990),
        make_chunk("a::0001", "float from insurance keeps growing", expert_id="e1", year=2008),
    ]
    (processed_dir / "chunks.jsonl").write_text(
        "\n".join(c.model_dump_json() for c in chunks) + "\n",
        encoding="utf-8",
    )

    cfg_path = tmp_path / "v1.yaml"
    cfg_path.write_text("retrieval:\n  store: chroma\n", encoding="utf-8")

    stats = index_expert(
        expert_id="e1",
        config_path=cfg_path,
        data_dir=tmp_path / "data",
        index_dir=tmp_path / "index",
        embedder=FakeEmbedder(),
    )
    assert stats.chunks_indexed == 2
    assert stats.total_expert_chunks == 2

    reopened = ChromaStore(persist_dir=stats.index_dir, embedder=FakeEmbedder())
    hits = reopened.search("insurance float", expert_id="e1", k=2)
    assert len(hits) == 2
    assert all(0.0 <= h.score <= 1.0 for h in hits)


def test_chroma_skip_existing_avoids_reembedding(tmp_path, make_chunk):
    from persona_llm.knowledge.chroma_store import ChromaStore
    from persona_llm.llm.fake import FakeEmbedder

    class CountingEmbedder(FakeEmbedder):
        def __init__(self) -> None:
            super().__init__()
            self.embedded_count = 0

        def embed(self, texts: list[str]) -> list[list[float]]:
            self.embedded_count += len(texts)
            return super().embed(texts)

    embedder = CountingEmbedder()
    store = ChromaStore(persist_dir=tmp_path / "chroma_resume", embedder=embedder)
    c1 = make_chunk("a::0000", "insurance float", expert_id="e1", year=1990)
    c2 = make_chunk("a::0001", "compounding capital", expert_id="e1", year=2008)

    store.add([c1], skip_existing=True)
    assert embedder.embedded_count == 1

    store.add([c1, c2], skip_existing=True)
    assert embedder.embedded_count == 2
    assert store.count(expert_id="e1") == 2


# --- HybridStore tests (BM25 + vector RRF, task T11) ---


def _hybrid_store(tmp_path):
    from persona_llm.knowledge.chroma_store import ChromaStore
    from persona_llm.knowledge.hybrid_store import HybridStore
    from persona_llm.llm.fake import FakeEmbedder

    chroma = ChromaStore(persist_dir=tmp_path / "chroma_hybrid", embedder=FakeEmbedder())
    return HybridStore(vector_store=chroma)


def test_hybrid_filters_by_expert_and_year(tmp_path, make_chunk):
    store = _seed(_hybrid_store(tmp_path), make_chunk)

    e1_results = store.search("insurance float", expert_id="e1", k=10)
    assert e1_results
    assert all(r.chunk.expert_id == "e1" for r in e1_results)

    y2008_results = store.search("insurance float", expert_id="e1", k=10, year=2008)
    assert y2008_results
    assert all(r.chunk.expert_id == "e1" and r.chunk.year == 2008 for r in y2008_results)
    assert y2008_results[0].chunk.chunk_id == "a::0001"


def test_hybrid_scores_normalised_sorted_and_k_respected(tmp_path, make_chunk):
    store = _seed(_hybrid_store(tmp_path), make_chunk)

    results = store.search("insurance float", expert_id="e1", k=10)
    scores = [r.score for r in results]
    assert all(0.0 <= s <= 1.0 for s in scores)
    assert scores == sorted(scores, reverse=True)
    assert len(store.search("insurance float", expert_id="e1", k=1)) == 1


def test_hybrid_bm25_rescues_exact_keyword_match(tmp_path, make_chunk):
    from persona_llm.knowledge.base import RetrievedChunk
    from persona_llm.knowledge.hybrid_store import HybridStore

    class EmptyVectorStore:
        def add(self, chunks):
            pass

        def search(self, query, expert_id, k=5, year=None):
            return []

    store = HybridStore(vector_store=EmptyVectorStore())
    store.add(
        [
            make_chunk("d1::0000", "General commentary on business valuation.", expert_id="e1"),
            make_chunk("d2::0000", "Trumpeting EBITDA is a pernicious practice.", expert_id="e1"),
        ]
    )
    hits = store.search("EBITDA", expert_id="e1", k=2)
    assert len(hits) == 1
    assert isinstance(hits[0], RetrievedChunk)
    assert hits[0].chunk.chunk_id == "d2::0000"
    assert 0.0 < hits[0].score <= 1.0


def test_hybrid_lazy_loads_bm25_from_processed_jsonl(tmp_path, make_chunk):
    from persona_llm.knowledge.chroma_store import ChromaStore
    from persona_llm.knowledge.hybrid_store import HybridStore
    from persona_llm.llm.fake import FakeEmbedder

    data_dir = tmp_path / "data"
    proc_dir = data_dir / "processed" / "e1"
    proc_dir.mkdir(parents=True)
    chunks = [
        make_chunk("a::0000", "Insurance float funds Berkshire investments.", expert_id="e1"),
        make_chunk("b::0000", "Gardening requires water and sunlight.", expert_id="e1"),
    ]
    (proc_dir / "chunks.jsonl").write_text(
        "\n".join(c.model_dump_json() for c in chunks) + "\n",
        encoding="utf-8",
    )

    chroma = ChromaStore(persist_dir=tmp_path / "chroma_lazy", embedder=FakeEmbedder())
    chroma.add(chunks)

    # New HybridStore instance without calling add(): should lazy-load BM25 from disk
    hybrid = HybridStore(vector_store=chroma, data_dir=data_dir)
    hits = hybrid.search("Berkshire float", expert_id="e1", k=2)
    assert hits
    assert hits[0].chunk.chunk_id == "a::0000"
    assert hits[0].score > 0.5
