# Expert Persona LLM

> A config-driven framework that simulates an expert's **knowledge, reasoning, and voice** from their own writings — with verbatim citations, calibrated retrieval guardrails, and an end-to-end evaluation harness.

[![Tests](https://img.shields.io/badge/offline%20tests-98%20passed-brightgreen)]()
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)]()
[![SDK](https://img.shields.io/badge/google--genai-Interactions%20API-4285F4)]()
[![Lint](https://img.shields.io/badge/lint-ruff-purple)]()

---

## 1. Problem & Design Goal

Most "AI persona" chatbots fail in two predictable ways:
1. **Unverified role-play**: they hallucinate quotes, numbers, and opinions the expert never expressed, and happily answer out-of-domain or false-premise questions.
2. **Hard-coded glue code**: adding a new expert means rewriting prompts, parsers, and API routes.

**Expert Persona LLM** cleanly separates **Knowledge Base**, **Persona Specification (YAML)**, and **Generation/Guardrails**:
- Adding a new expert requires **1 YAML file + 1 raw data folder — zero Python changes** (enforced by [`tests/test_generality.py`](tests/test_generality.py), which builds a synthetic expert end-to-end and asserts `0` occurrences of demo expert IDs anywhere under `src/`).
- Every factual claim must carry a **verbatim citation** verified against the retrieved chunk text before returning to the user.
- Every iteration (V1 → V2 → V3 → V3-opt & V3-graph) is measured against a fixed 48-question golden set (`eval/golden_set.jsonl`), with thresholds tuned only on a disjoint 16-question dev set (`eval/dev_set.jsonl`).

### Demo Experts (same codebase, zero expert-specific code)
| Expert | Corpus | Documents | Chunks | Years |
|---|---|---:|---:|---|
| **Chip Huyen** (`chip_huyen`) | Technical ML/AI blog posts, book resources & ML Interviews chapters | 112 (`30 HTML, 82 MD`) | 1,196 | 2018–2025 |
| **Warren Buffett** (`warren_buffett`) | Berkshire Hathaway shareholder letters, Owner's Manual & Q&A/interview transcripts | 63 (`21 HTML, 28 PDF, 14 MD`) | 3,455 | 1977–2026 |

---

## 2. Architecture

```mermaid
flowchart LR
    subgraph Offline["Offline Ingestion & Indexing"]
        RAW["data/raw/<expert_id>\n(HTML / PDF / Markdown)"] --> LOAD["Loaders + Normalizer"]
        LOAD --> VAL["7-Rule Validator\n(validation report)"]
        VAL --> CHK["Deterministic Chunker\n(1500 chars, 200 overlap)"]
        CHK --> CHROMA["ChromaDB\n(gemini-embedding-2)"]
        CHK --> BM25["BM25Plus Index\n(lazy-loaded from chunks.jsonl)"]
        CHK -. optional extra .-> LR["LightRAGStore\n(Graph RAG experiment)"]
    end

    subgraph Online["Online Query Pipeline (ExpertChat)"]
        Q["User Question"] --> YF["Regex Year Filter\n(0 tokens, 0 ms)"]
        YF --> HYB["HybridStore\n(RRF + Peak Cosine Calibration)"]
        CHROMA --> HYB
        BM25 --> HYB
        HYB --> GR{"Guardrail\nbest_score < 0.60?"}
        GR -- "Yes (0 gen tokens)" --> REF["Expert Refusal Message"]
        GR -- "No" --> PB["Static Persona System Prompt\n+ Budgeted Context (≤1200 tok)"]
        YAML["experts/<expert_id>.yaml"] --> PB
        PB --> LLM["Gemini Interactions API\n(Structured JSON Output)"]
        LLM --> CIT["Verbatim Citation Verifier\n(drops fabricated quotes)"]
        CIT --> OUT["ExpertAnswer\n(CLI / FastAPI SSE / Streamlit UI)"]
    end
```

### Strict Module Dependency Boundaries
- `persona`: depends only on `pydantic` & `pyyaml` (zero internal imports).
- `ingestion`: depends only on loaders/parsers & `pydantic` (never imports `llm`, `knowledge`, or `generation`).
- `llm`: isolates all external API calls behind `LLMClient` and `Embedder` protocols; unit tests use deterministic `FakeLLM` / `FakeEmbedder` with zero network calls.
- `knowledge`: implements the `KnowledgeStore` protocol (`InMemoryStore`, `ChromaStore`, `HybridStore`, optional `LightRAGStore`); never imports `persona` or `generation`.
- `api` & `ui`: thin delivery layers over `ExpertChat` (`FastAPI` with SSE `/ask/stream` and `Streamlit` chat UI with year filtering, expandable citations, and token/latency telemetry).

---

## 3. Demo

![Expert Persona LLM Streamlit UI](docs/assets/streamlit_ui.png)

### Interactive CLI Output (real run)
```text
$ uv run python -m persona_llm.pipeline --expert chip_huyen --config configs/v3_opt.yaml \
    "How does RAG differ from finetuning when adapting foundation models?"

=== Chip Huyen (chip_huyen) ===
Refused: False
Answer:
RAG was originally developed to overcome a model's context limitations, allowing tasks
requiring extensive background knowledge that exceeds a model's context window by retrieving
relevant information from external memory and using it to generate more accurate responses.
Finetuning, on the other hand, involves training a model on how to respond so you do not have
to specify that in your prompt.
Citations:
  - [ch_2025_aie-book-chapter-summaries::0016] "RAG was originally developed to overcome a model's context limitations..."
  - [ch_2023_llm-engineering::0015] "Finetuning is for teaching a model how to respond..."
Usage: model=gemini-3.5-flash-lite in=1621 out=350 latency_ms=2140.5
```

### API & UI Entry Points
- **FastAPI + SSE streaming**: `uv run uvicorn persona_llm.api.app:app --reload` → `GET /health`, `GET /experts`, `POST /ask`, `POST /ask/stream` (uses the **V3-opt** `HybridStore` backend, supports optional multi-turn `history`, and `/ask/stream` performs **post-verification SSE** so verbatim citations are checked before emitting `event: token` + `event: done`).
- **Streamlit UI**: `uv run streamlit run src/persona_llm/ui/streamlit_app.py` → runs **V3-opt** (`HybridStore`, `min_score=0.60`, auto year filter, 1,200-token context budget) with **multi-turn conversation memory** (last 6 turns, auto-reset when switching experts), config-driven sample question buttons, expandable verbatim citations with source links, and per-turn token/latency/top-score telemetry.

---

## 4. Benchmarks (Measured on 48-Question Golden Set)

All runs below were evaluated on the exact same 48-question golden set (`24 warren_buffett` + `24 chip_huyen`: 16 factual, 10 reasoning, 6 temporal, 4 style, 6 out-of-domain traps, 6 false-premise traps) using `gemini-3.5-flash-lite` (generation & judge) and `gemini-embedding-2` (embeddings). Full JSON & Markdown reports are archived in `eval/reports/`.

### Main Progression: V1 → V2 → V3 → V3-opt

| Metric | Target (`EVAL_SPEC`) | **V1 Baseline** (`chroma`, minimal prompt, no guardrail) | **V2** (`hybrid`, full persona, `min_score=0.60`) | **V3** (`V2 + year_filter + LLM query_rewrite`) | **V3-opt** (`year_filter`, no rewrite, `≤1200` ctx tok) |
|---|---:|---:|---:|---:|---:|
| `retrieval_hit@5` | ≥ 0.85 | 0.812 | 0.812 | 0.812 | **0.812** (`chip_huyen` 1.000) |
| `answer_correctness` | ≥ 0.80 | 0.931 | 0.938 | 0.862 | **0.969** (`31/32` ✅) |
| `faithfulness` | ≥ 0.90 | 1.000 | 0.973 | 0.990 | **0.967** ✅ |
| `citation_validity` | ≥ 0.95 | 1.000 | 0.952 | 0.968 | **0.990** ✅ |
| `citation_coverage` | ≥ 0.85 | 1.000 | 1.000 | 1.000 | **1.000** ✅ |
| `trap_refusal_rate` | ≥ 0.90 | 0.583 | **1.000** | **1.000** | **1.000** (`12/12` ✅) |
| `false_refusal_rate` | ≤ 0.10 | 0.083 | **0.000** | 0.111 | **0.000** (`0/36` ✅) |
| `year_accuracy` | ≥ 0.85 | 1.000 | 1.000 | 1.000 | **1.000** (`temporal corr` 0.833 ✅) |
| `persona_consistency` | ≥ 4.0 / 5 | 4.15 / 5 | **4.57 / 5** | 4.46 / 5 | **4.43 / 5** ✅ |
| `latency_p50_ms` | — | 1,740.8 | 2,077.2 | 3,674.9 | **2,460.0** (`-33.1%` vs V3) |
| `tokens_per_query` | — | 1,842.3 | 2,686.6 | 2,764.1 | **2,175.8** (`-19.0%` vs V2, `-21.3%` vs V3) |
| **Failed items (of 48)** | — | 17 | 12 | 14 | **9** (best overall) |

> *Note on `latency_p95_ms`*: Under Gemini Free Tier's 15 RPM limit, occasional 429 backoff waits skew p95 (`3.6s` V1, `6.6s` V2, `37.3s` V3, `17.5s` V3-opt); median latency (`p50`) reflects true end-to-end model latency.

### Graph RAG Experiment (`V3-graph`: LightRAG vs HybridStore)

Controlled apples-to-apples benchmark on a complete document (`ch_2024_sampling`, 23 chunks, `lightrag-hku==1.4.9.7`, `mode="hybrid"`, `entity_extract_max_gleaning=0`, archived in [`eval/reports/20261209_t14_lightrag_subset_bench.json`](eval/reports/20261209_t14_lightrag_subset_bench.json)):

| Metric (23 chunks `ch_2024_sampling`) | `HybridStore` (Chroma + BM25) | `LightRAGStore` (`gleaning=0`) | Delta |
|---|---:|---:|---:|
| Index time | **3.08 s** | 195.74 s | **63.6× slower** |
| Index LLM calls / tokens | **0 / 0** | 27 / 87,434 tokens (~3,801 tok/chunk) | Extrapolated 3,914 chunks ≈ **14.9M tokens** |
| Index embeddings | **23** | 231 | **~10.0× embeddings** |
| Quality (`hit@5` / `corr` / `faith` / `trap_ref`) | `1.0 / 1.0 / 1.0 / 1.0` | `1.0 / 1.0 / 1.0 / 1.0` | Parity |
| Generation `tokens_per_query` | **631.8** | 2,391.0 | **3.8× higher** (no absolute score for early refusal) |

**Decision ([`ADR-009`](docs/DECISIONS.md))**: Keep `HybridStore` as the default backend; keep `LightRAGStore` as an optional extra (`uv sync --extra graph`).

---

## 5. Error Analysis (6 Real Cases: Symptom → Root Cause → Fix → Result)

Full V1 taxonomy and breakdown live in [`docs/ERROR_ANALYSIS.md`](docs/ERROR_ANALYSIS.md). Six representative engineering findings from our runs:

1. **False-premise traps answered with `refused=False` (`wb-p-01`, `ch-p-01`, 5/6 traps in V1)**
   - *Symptom*: The model accurately refuted false premises (*"Shucks, you've got that quite backward!"*, `faithfulness=1.0`), yet set `refused=False`, dragging `trap_refusal_rate` to `0.583`.
   - *Root cause*: `_GROUNDING_RULES` only instructed setting `refused=True` for missing information, not for contradicting premises.
   - *Fix (V2)*: Added a general false-premise rule (`refused=True`, `refusal_reason="false_premise"`, plus grounded correction).
   - *Result*: `trap_refusal_rate` jumped **`0.583 → 1.000`** (`12/12`).

2. **Over-cautious refusals on applied reasoning scenarios (`ch-r-01`, `ch-r-03`, `ch-r-05` in V1)**
   - *Symptom*: Retrieval hit the exact source posts (`hit@5=1.0`), yet V1 refused because exact scenario words (*"holiday sale"*, *"customer-support bot"*) did not appear verbatim.
   - *Root cause*: Minimal V1 prompt lacked `reasoning_framework` and `few_shots`, causing literal refusal behavior.
   - *Fix (V2)*: Enabled `persona_mode: full` and clarified that domain principles from context should be applied to hypothetical scenarios with verbatim citations.
   - *Result*: `false_refusal_rate` dropped **`0.083 → 0.000`** (`0/36`).

3. **Rank-only RRF inflation broke the retrieval guardrail (`eval/dev_set.jsonl` during T12)**
   - *Symptom*: Standard normalized RRF scored out-of-domain dev traps (*"sub-3-hour marathon"*, *"skincare"*) at `0.82–0.99`, yielding `0%` trap separation at any threshold.
   - *Root cause*: RRF depends solely on relative rank (`1/(k+r)`), discarding absolute semantic similarity.
   - *Fix (V2)*: Preserved RRF ordering while calibrating the top score to peak absolute vector cosine similarity (`HybridStore.search`). On `eval/dev_set.jsonl`, in-domain queries (`0.706–0.829`) separated cleanly from traps (`0.457–0.582`), yielding `min_score=0.60` (`trap_refusal=1.00, false_refusal=0.00`).

4. **Cross-year noise on temporal questions (`wb-t-02`, `wb-t-03` in V1/V2)**
   - *Symptom*: Asking about the 2008 or 2023 Berkshire letter returned 2–4/5 chunks from other years (`1996`, `2014`, `2024`), missing key passages (`temporal correctness = 0.667`).
   - *Root cause*: Year filtering was disabled in V1/V2.
   - *Fix (V3 / V3-opt)*: Enabled zero-token regex year extraction (`year_filter: true`), giving 5/5 chunks from the target year.
   - *Result*: `wb-t-03` passed and `temporal correctness` rose **`0.667 → 0.833`**.

5. **LLM `query_rewrite` regression on clear queries (V3 vs V2)**
   - *Symptom*: Running `LIGHT_MODEL` query rewrite on every question dropped `answer_correctness` (`0.938 → 0.862`), introduced 4 `FALSE_REFUSAL`s (`0.000 → 0.111`), and added `+1.60s` to `latency_p50`.
   - *Root cause*: Keyword-compressed rewrites lowered cosine similarity below the `0.60` guardrail threshold calibrated on natural questions.
   - *Fix (V3-opt)*: Kept `year_filter: true` (regex, 0 ms) and disabled `query_rewrite: false`, while tightening context budget to `1,200` tokens.
   - *Result*: `answer_correctness` reached **`0.969`**, `false_refusal_rate` returned to **`0.000`**, and `tokens_per_query` dropped **`-21.3%`**.

6. **Textbook voice drift under minimal persona (`wb-f-02` in V1)**
   - *Symptom*: Correct answer (`4/5`), but judge scored `persona=2/5` for sounding like a finance textbook.
   - *Fix (V2)*: Full persona YAML (`tone`, `signature_phrases`, `avoid`, `reasoning_framework`, grounded `few_shots`).
   - *Result*: Overall `persona_consistency` jumped **`4.15 → 4.57 / 5`** (`wb-f-02` rose to `5/5`).

---

## 6. Quickstart

### Local (`uv`)
```bash
# 1. Install dependencies (add `--extra graph` for optional LightRAGStore)
uv sync

# 2. Configure API key
cp .env.example .env            # set GEMINI_API_KEY

# 3. Download public source data (not committed to git)
uv run python scripts/download_data.py --expert all

# 4. Ingest & index (Windows: use `./tasks.ps1 <task> -Expert <id>`)
make ingest EXPERT=chip_huyen && make index EXPERT=chip_huyen
make ingest EXPERT=warren_buffett && make index EXPERT=warren_buffett

# 5. Run offline test suite & linter (0 API calls)
make check

# 6. Launch API or UI
make api    # FastAPI on http://localhost:8000
make ui     # Streamlit on http://localhost:8501
```

### Docker
```bash
docker build -t expert-persona-llm .
# Run FastAPI (default, port 8000)
docker run -p 8000:8000 --env-file .env -v $(pwd)/data:/app/data expert-persona-llm
# Or override CMD to run Streamlit (port 8501)
docker run -p 8501:8501 --env-file .env -v $(pwd)/data:/app/data expert-persona-llm \
  uv run streamlit run src/persona_llm/ui/streamlit_app.py --server.address 0.0.0.0 --server.port 8501
```

---

## 7. Adding a New Expert (Zero Code Changes)

1. **Create persona YAML**: copy [`experts/_template.yaml`](experts/_template.yaml) to `experts/<expert_id>.yaml` and fill domain, tone, grounded `signature_phrases`, `reasoning_framework`, `refusal_message`, and `few_shots`.
2. **Add source documents**: place raw `.md`, `.html`, or `.pdf` files and a `manifest.jsonl` inside `data/raw/<expert_id>/` (schema in [`docs/DATA_SPEC.md`](docs/DATA_SPEC.md)).
3. **Ingest & index**:
   ```bash
   make ingest EXPERT=<expert_id>
   make index EXPERT=<expert_id>
   ```
The new expert is immediately available in the CLI, FastAPI (`GET /experts`, `POST /ask`, `POST /ask/stream`), and Streamlit UI without touching any Python code.

---

## 8. Limitations & Future Work

- **Free Tier model, self-judge bias & rate limits**: Full 48-question benchmarks were run with `gemini-3.5-flash-lite` for both generation and judging (which can introduce mild self-preference bias) because `gemini-4-*` experienced intermittent `503`s and `gemini-3.5-flash` is capped at 20 RPD on Free Tier. Switching `GEN_MODEL=gemini-4-hydrogen` and `JUDGE_MODEL=gemini-4-neon` on a Paid Tier key is a one-line `.env` change.
- **Post-verification SSE**: `/ask/stream` verifies verbatim citations before emitting SSE chunks (trading TTFT for zero fabricated citations).
- **Multi-year `retrieval_hit@5` on Buffett**: Warren Buffett revisits core themes (EBITDA, float, intrinsic value) across dozens of letters; 6 `RETRIEVAL_MISS` items in V2/V3-opt still scored `4–5/5` correctness from other valid letters. Expanding `expected_sources` (human-curated) or adding a cross-encoder reranker would further improve exact-letter recall.
- **Human judge calibration**: The calibration harness (`make eval-calibrate`, `eval/judge_calibration.jsonl`) is implemented and tested, awaiting ≥ 15 human-labeled samples to formally verify ≥ 80% judge-human agreement.
- **Prefix caching**: `ExpertChat` pre-renders a bit-for-bit deterministic static `system_instruction` and tracks `Usage.cached_tokens` from the Interactions API; current persona prompts (~600–800 tokens) sit below Gemini's implicit prefix cache threshold (≥ 1,024–2,048 tokens) and will automatically benefit as persona specs or few-shot libraries grow.

---

## 9. Data Sources & Licensing

Raw writings belong to their respective authors and are **not** redistributed in this repository (`.gitignore` excludes `data/raw/`, `data/index/`, and `.env`):
- **Chip Huyen**: Public blog posts from [huyenchip.com/blog](https://huyenchip.com/blog/) and open-source ML engineering notes on GitHub (see [`docs/DATA_SPEC.md`](docs/DATA_SPEC.md)).
- **Warren Buffett**: Public Berkshire Hathaway shareholder letters (1977–2024) from [berkshirehathaway.com/letters](https://www.berkshirehathaway.com/letters/letters.html).

`scripts/download_data.py` fetches these public documents respectfully (`robots.txt` + ≥ 1s delay) for personal, educational, and evaluation use only. Framework code in this repository is licensed under the MIT License.
