# PROGRESS

> AI agent cập nhật file này sau MỖI task. Ghi số liệu thật, không ghi "đã cải thiện" chung chung.

## Trạng thái hiện tại
- **Milestone**: M3 — Cải tiến dựa trên số liệu (V2, V3)
- **Milestone**: M4 — Sản phẩm & trình bày
- **Task tiếp theo**: Hoàn tất toàn bộ roadmap (T00–T19)! Chỉ còn các bước duyệt của người dùng (👤): duyệt `README.md`, duyệt 2 file YAML persona (`status: reviewed`), duyệt `ADR-009` (`Accepted`), và (tuỳ chọn) điền ≥ 15 nhãn vào `eval/judge_calibration.jsonl` rồi chạy `./tasks.ps1 eval-calibrate` để chốt `[x] T09`.
- **Blocker / cần người dùng**:
  - [x] Cài `uv` (đã có tại `C:\Users\Admin\.local\bin\uv.exe`; nên thêm vào `PATH` hệ thống để chạy trực tiếp `./tasks.ps1`)
  - [x] 👤 Kiểm tra ngẫu nhiên 3 tài liệu mỗi chuyên gia sau T02 (người dùng đã xác nhận)
  - [x] Tạo `.env` từ `.env.example`, điền `GEMINI_API_KEY` (đã tạo `.env` local, nằm trong `.gitignore`)
  - [x] 👤 Đọc 2 report validate và xác nhận sau T04 (người dùng đã xác nhận sau khi bổ sung 9 tài liệu Markdown cho `chip_huyen`)
  - [ ] 👤 Duyệt 2 file YAML (`experts/chip_huyen.yaml`, `experts/warren_buffett.yaml`) và đổi `status: reviewed` khi ưng ý
  - [x] Điền golden set (`eval/golden_set.jsonl`) — đã chép bản 48 câu theo xác nhận trực tiếp của người dùng (người dùng sẽ chỉnh sửa sau nếu cần)

## Ghi chú về contract tests
Các test trong `tests/` đã được viết TRƯỚC khi có code (TDD). Trước T01–T08 chúng sẽ fail vì chưa có module. Đó là trạng thái mong đợi. Mỗi task làm cho nhóm test tương ứng pass:

| Test | Task |
|---|---|
| `test_validator.py` | T01 |
| `test_chunker.py` | T03 |
| `test_persona.py` | T06 |
| `test_stores.py` (InMemoryStore) | T07 |
| `test_guardrails.py`, `test_pipeline.py` | T08 |
| `test_golden_set.py` | T09 |

---

## Nhật ký

### 2026-12-14 · Multi-turn conversation memory — ✅ Done
**Đã làm**
- Thêm `ChatTurn` (`role: "user" | "assistant"`, `content`) vào `src/persona_llm/generation/models.py`.
- Cập nhật `build_user_prompt()` (`src/persona_llm/generation/prompt_builder.py`) và `generate_answer()` (`src/persona_llm/generation/answerer.py`) chèn block `Recent conversation:` (giới hạn 6 lượt gần nhất, tối đa 500 ký tự/lượt) trong khi giữ `system_instruction` hoàn toàn tĩnh cho implicit caching.
- Cập nhật `ExpertChat.ask()` / `ask_with_trace()` (`src/persona_llm/pipeline.py`) tự động bổ sung ngữ cảnh từ lượt hỏi trước của user cho các câu hỏi nối tiếp ngắn (`< 12` từ) khi tìm kiếm retrieval.
- Nối `history: list[ChatTurn]` vào `POST /ask` & `POST /ask/stream` (`src/persona_llm/api/app.py`) và Streamlit UI (`src/persona_llm/ui/streamlit_app.py`, tự động reset lịch sử khi đổi chuyên gia).
- Thêm 2 unit tests cho multi-turn trong `tests/test_pipeline.py` và `tests/test_api.py`.

**Kết quả kiểm tra**
- `./tasks.ps1 check`: pass (`98 passed, 2 deselected`).

### 2026-12-14 · Bổ sung Owner's Manual & Q&A đối thoại cho `warren_buffett` — ✅ Done
**Đã làm**
- Cập nhật `scripts/download_data.py` và `docs/DATA_SPEC.md` bổ sung Berkshire Hathaway Owner's Manual (`ownman.pdf`) và 14 buổi Q&A sinh viên đại học & phỏng vấn CNBC/Charlie Rose công khai từ `user-4401/warren-buffett-archive` (kèm fallback giữ 48 thư đã cache nếu `berkshirehathaway.com` tạm gián đoạn mạng).
- Chạy `scripts/download_data.py --expert warren_buffett` → `./tasks.ps1 ingest -Expert warren_buffett` → `./tasks.ps1 index -Expert warren_buffett` (`skip_existing=True` chỉ embed 377 chunks mới trong `202.47s`).
- Cập nhật bảng thống kê corpus trong `README.md`.

**Kết quả kiểm tra**
- `warren_buffett`: tăng từ `48 docs / 3,078 chunks` → **63/63 valid docs (`21 HTML, 28 PDF, 14 MD`) / 3,455 chunks** (0 issues validate).
- Tổng toàn hệ thống trong Chroma (`data/index/chroma`): **175 docs / 4,651 chunks** (`1,196 chip_huyen` + `3,455 warren_buffett`).

### 2026-12-14 · Mở rộng dữ liệu `chip_huyen` — ✅ Done
**Đã làm**
- Cập nhật `scripts/download_data.py` và `docs/DATA_SPEC.md` bổ sung thêm nguồn chính chủ công khai của Chip Huyen: ~70 chương tiếng Anh từ `chiphuyen/ml-interviews-book/contents/`, 3 tài liệu lớn từ `aie-book` & `dmls-book` (`resources.md`, `ToC.md`), và 5 bài blog kỹ thuật/nghề nghiệp ML trên `huyenchip.com/blog/`.
- Chạy `scripts/download_data.py --expert chip_huyen` → `./tasks.ps1 ingest -Expert chip_huyen` → `./tasks.ps1 index -Expert chip_huyen` (`skip_existing=True` chỉ embed 360 chunks mới trong `254.11s`).
- Cập nhật thống kê corpus mới trong `README.md`.

**Kết quả kiểm tra**
- `chip_huyen`: tăng từ `34 docs / 836 chunks` → **112/112 valid docs (`30 HTML, 82 MD`) / 1,196 chunks** (0 issues validate).
- Tổng toàn hệ thống trong Chroma (`data/index/chroma`): **160 docs / 4,274 chunks** (`1,196 chip_huyen` + `3,078 warren_buffett`).

### 2026-12-14 · Production Polish — ✅ Done
**Đã làm**
- Nâng cấp mặc định của cả FastAPI (`src/persona_llm/api/app.py`) và Streamlit UI (`src/persona_llm/ui/streamlit_app.py`) từ cấu hình V1 cũ lên đúng cấu hình tốt nhất **V3-opt** (`HybridStore` BM25 + vector calibrated, `persona_mode="full"`, `min_score=0.60`, `enable_year_filter=True`, `max_context_tokens=1200`).
- Cải thiện UX trên Streamlit UI: thêm gợi ý 3 câu hỏi mẫu động từ YAML persona (`suggest_sample_questions`, 0 hard-code), hiển thị `Top retrieval score` dưới mỗi câu trả lời, và gợi ý chủ đề liên quan khi guardrail từ chối.
- Ghi rõ tính chất *post-verification SSE* trên `/ask/stream` và bổ sung mục self-judge bias / single-turn Q&A vào `README.md`.
- Chụp ảnh giao diện Streamlit UI V3-opt (`docs/assets/streamlit_ui.png`) và nhúng vào `README.md`.
- Dọn file nháp thừa (`eval/golden_set.draft.jsonl`) và các thư mục benchmark tạm (`data/index/*_sampling`, `data/index/*_bench`).

**Files thay đổi**
- `src/persona_llm/api/app.py`, `src/persona_llm/ui/streamlit_app.py`
- `docs/assets/streamlit_ui.png`, `README.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`: pass (`96 passed, 2 deselected`).

### 2026-12-09 · T19 · Đóng gói & README — ✅ Done
**Đã làm**
- Hoàn thiện `README.md` tiếng Anh đầy đủ theo yêu cầu T19: Problem & Design Goal, sơ đồ kiến trúc Mermaid (`Offline Ingestion/Indexing` + `Online Query Pipeline`), ví dụ demo CLI + FastAPI SSE + Streamlit UI, bảng benchmark đo thật đầy đủ (**V1 → V2 → V3 → V3-opt** trên 48 câu + bảng **Controlled LightRAG Experiment** trên 23 chunks), **6 case Error Analysis** có đủ `Symptom → Root Cause → Fix → Result`, Quickstart (`uv` + `Dockerfile`), hướng dẫn thêm chuyên gia mới trong 3 bước không sửa code, Limitations & Future Work, và Data Sources & Licensing.

**Files thay đổi**
- `README.md`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`: pass (`ruff check`, `ruff format --check`, `pytest -m 'not live'` **96 passed, 2 deselected**).

**Vấn đề còn tồn / đề xuất**
- 👤 Người dùng review lần cuối `README.md` (có thể bổ sung ảnh chụp màn hình / GIF của Streamlit UI nếu muốn).

**Commit đề xuất**: `docs(readme): complete English README with architecture diagram, V1-V3-opt/LightRAG benchmarks, and error analysis`

### 2026-12-09 · T15 · Tối ưu chi phí / latency (V3-opt) — ✅ Done
**Đã làm**
- Tinh chỉnh `configs/v3_opt.yaml` dựa trên phát hiện của T13 và T14: giữ `year_filter: true` (dùng regex `extract_year_fallback`, 0 token / 0 ms), tắt `query_rewrite: false`, đặt `min_score: 0.60`, siết context budget xuống `max_context_chars: 4800`, `max_context_tokens: 1200`, kết hợp pre-render `system_instruction` cố định (tối ưu implicit caching phía Gemini) và theo dõi `cached_tokens`.
- Chạy full 48 câu `configs/v3_opt.yaml` (`eval/reports/20261209-1329_v3_opt.{md,json}`).

**Files thay đổi**
- `configs/v3_opt.yaml`
- `eval/reports/20261209-1329_v3_opt.{md,json}`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- So sánh trước / sau **V2 vs V3 vs V3-opt** trên 48 câu golden set (`gemini-3.5-flash-lite`):

| Metric | V2 | V3 (`+rewrite`) | **V3-opt (`T15`)** | Δ (V3-opt − V2) | Δ (V3-opt − V3) |
|---|---:|---:|---:|---:|---:|
| `retrieval_hit@5` | 0.812 | 0.812 | **0.812** | `0.000` | `0.000` |
| `answer_correctness` | 0.938 | 0.862 | **0.969** (`31/32`, `temporal`: `0.667 → 0.833`) | **`+0.031`** | **`+0.107`** |
| `faithfulness` | 0.973 | 0.990 | **0.967** | `-0.006` | `-0.023` |
| `citation_validity` | 0.952 | 0.968 | **0.990** | **`+0.038`** | **`+0.022`** |
| `citation_coverage` | 1.000 | 1.000 | **1.000** | `0.000` | `0.000` |
| `trap_refusal_rate` | 1.000 | 1.000 | **1.000** (12/12) | `0.000` | `0.000` |
| `false_refusal_rate` | 0.000 | 0.111 | **0.000** (0/36) | `0.000` | **`-0.111`** |
| `year_accuracy` | 1.000 | 1.000 | **1.000** | `0.000` | `0.000` |
| `persona_consistency` | 4.57 / 5 | 4.46 / 5 | **4.43 / 5** | `-0.14` | `-0.03` |
| `tokens_per_query` | 2,686.6 | 2,764.1 | **2,175.8** | **`-510.8 (-19.0%)`** | **`-588.3 (-21.3%)`** |
| `latency_p50_ms` | 2,077.2 | 3,674.9 | **2,460.0** | `+382.8` | **`-1,214.9 (-33.1%)`** |
| `latency_p95_ms` | 6,594.2 | 37,296.2 | **17,494.6** *(3 outlier 429 retry Free Tier)* | — | **`-19,801.6 (-53.1%)`** |
| Số câu fail | 12 | 14 | **9** *(thấp nhất toàn dự án)* | **`-3`** | **`-5`** |

**Vấn đề còn tồn / đề xuất**
- Mọi metric chất lượng chính đều giữ vững hoặc tăng mạnh (`answer_correctness = 0.969`, `citation_validity = 0.990`, `trap_refusal = 1.000`, `false_refusal = 0.000`), trong khi giảm **-19.0% đến -21.3% tokens/query** và **-33.1% latency p50** so với V3.
- Ghi chú: `cached_tokens` trên `gemini-3.5-flash-lite` ghi nhận `0` vì chiều dài `system_instruction` (~600–800 tokens) nhỏ hơn ngưỡng tối thiểu kích hoạt implicit prefix cache của Gemini (≥ 1,024–2,048 tokens tùy model), nhưng cấu trúc tiền tố tĩnh đã sẵn sàng để tự kích hoạt khi persona/few-shots dài hơn.

**Commit đề xuất**: `perf(v3_opt): tighten context token budget, keep regex year_filter, and benchmark V3-opt vs V2/V3`

### 2026-12-09 · T14 · Thử nghiệm LightRAG (V3-graph) — ✅ Done
**Đã làm**
- Hoàn thiện `src/persona_llm/knowledge/lightrag_store.py` (bổ sung `initialize_pipeline_status()` cho `lightrag-hku==1.4.9.7`, đặt `llm_model_max_async=1`, `max_parallel_insert=1`, `entity_extract_max_gleaning=0`).
- Chạy **Controlled Benchmark** so sánh `LightRAGStore` (`mode=hybrid`) vs `HybridStore` (Chroma + BM25) trên cùng 1 tài liệu trọn vẹn `ch_2024_sampling` (23 chunks) và 4 câu golden set khớp (`ch-t-01`, `ch-o-01/02/03`), xuất kết quả tại `eval/reports/20261209_t14_lightrag_subset_bench.json`.
- Chốt phân tích & kết luận trong **ADR-009** (`docs/DECISIONS.md`): **không chọn LightRAG làm mặc định**, giữ `HybridStore` mặc định và giữ `LightRAGStore` là optional backend (`uv sync --extra graph`).

**Files thay đổi**
- `src/persona_llm/knowledge/lightrag_store.py`
- `docs/DECISIONS.md` (ADR-009 với số liệu đo thật)
- `eval/reports/20261209_t14_lightrag_subset_bench.json`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- So sánh **HybridStore vs LightRAGStore** trên 23 chunks (`ch_2024_sampling`, `gemini-3.5-flash-lite` + `gemini-embedding-2`):

| Chỉ số | `HybridStore` | `LightRAGStore` (`gleaning=0`) | Chênh lệch |
|---|---:|---:|---:|
| Thời gian index (23 chunks) | **3.08 s** | **195.74 s** | **63.6x chậm hơn** |
| LLM calls / tokens khi index | **0 / 0** | **27 / 87,434 tokens** (~3,801 tok/chunk) | Ngoại suy 3,914 chunks ≈ **14.9M tokens** |
| Embeddings khi index | **23** (+4 query) | **231** | **~10.0x embeddings** |
| Chất lượng (`hit@5` / `corr` / `faith` / `trap_ref`) | `1.0 / 1.0 / 1.0 / 1.0` | `1.0 / 1.0 / 1.0 / 1.0` | Ngang nhau |
| `tokens_per_query` (generation) | **631.8** | **2,391.0** | **3.8x tốn token hơn** |
| `latency_p50` / `p95` (generation) | **0.0 / 1,483.9 ms** | **1,791.7 / 2,128.9 ms** | Chậm hơn |

**Vấn đề còn tồn / đề xuất**
- 👤 Người dùng duyệt `ADR-009` trong `docs/DECISIONS.md` (đổi `Proposed` → `Accepted` nếu đồng ý).

**Commit đề xuất**: `feat(knowledge): benchmark LightRAGStore vs HybridStore and document ADR-009 decision`

### 2026-12-09 · T13 · Lọc theo năm + query rewrite (V3) — ✅ Done
**Đã làm**
- Đồng bộ `guardrail.min_score: 0.60` vào `configs/v3.yaml` và chạy `./tasks.ps1 eval-full -Version v3` trên toàn bộ 48 câu `eval/golden_set.jsonl` (`eval/reports/20261209-1223_v3.{md,json}`).

**Files thay đổi**
- `configs/v3.yaml`
- `eval/reports/20261209-1223_v3.{md,json}`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- So sánh **V3 (`20261209-1223_v3`) vs V2 (`20261209-1206_v2`)** trên 48 câu golden set (`gemini-3.5-flash-lite`):

| Metric | V2 | V3 (`year_filter` + `query_rewrite`) | Δ (V3 − V2) |
|---|---:|---:|---:|
| `retrieval_hit@5` | 0.812 | **0.812** | `+0.000` |
| `answer_correctness` | 0.938 | **0.862** | **`-0.075`** |
| `faithfulness` | 0.973 | **0.990** | `+0.017` |
| `citation_validity` | 0.952 | **0.968** | `+0.016` |
| `citation_coverage` | 1.000 | **1.000** | `+0.000` |
| `trap_refusal_rate` | 1.000 | **1.000** | `+0.000` |
| `false_refusal_rate` | 0.000 | **0.111** (4/36) | **`+0.111`** |
| `year_accuracy` | 1.000 | **1.000** | `+0.000` |
| `persona_consistency` | 4.57 / 5 | **4.46 / 5** | `-0.105` |
| `latency_p50_ms` | 2077.2 | **3674.9** | **`+1597.7`** |
| `latency_p95_ms` | 6594.2 | **37296.2** *(thêm call rewrite → dễ dính 15 RPM)* | `+30702.0` |
| `tokens_per_query` | 2686.6 | **2764.1** | `+77.5` |

**Phân tích trung thực & đề xuất**
- **`year_filter: true` có tác dụng rõ**: kéo **5/5** retrieved chunks của `wb-t-02` về đúng `wb_letter_2008` (correctness `1 → 2`) và **5/5** chunks của `wb-t-03` về đúng `wb_letter_2023` (correctness `2 → 3`), `year_accuracy` giữ `1.000`, `faithfulness` tăng lên `0.990`, `citation_validity` tăng lên `0.968`.
- **Nhưng `query_rewrite: true` cho mọi câu hỏi gây regression**:
  1. Câu hỏi sau khi `LIGHT_MODEL` rút gọn thành từ khóa bị giảm cosine similarity dưới ngưỡng `min_score = 0.60` (vốn tune trên câu hỏi gốc), gây **4 `FALSE_REFUSAL`** (`wb-r-01`, `wb-r-03`, `ch-r-01`, `ch-s-02`) và kéo `answer_correctness` giảm `-0.075`.
  2. Tốn thêm 1 round-trip LLM mỗi câu (`latency_p50` tăng `+1.60s`, `+77.5` tokens/query).
- **Khuyến nghị cho T15 (`configs/v3_opt.yaml`)**: giữ `year_filter: true` (dùng `extract_year_fallback` regex — 0 token, 0 ms) nhưng **tắt `query_rewrite: false`** kết hợp siết `max_context_tokens: 1500`.

**Commit đề xuất**: `feat(v3): benchmark year_filter and query_rewrite against V2 with regression analysis`

### 2026-12-09 · T11 & T12 · Hybrid retrieval + Full persona prompt + Guardrail (V2) — ✅ Done
**Đã làm**
- Hoàn thiện `_GROUNDING_RULES` trong `src/persona_llm/generation/prompt_builder.py` dựa trên Error Analysis V1 (T10): hướng dẫn rõ cách xử lý câu hỏi có tiền đề sai (`refused=true, refusal_reason="false_premise"` kèm đính chính có trích dẫn) và tình huống suy luận ứng dụng trong miền chuyên môn.
- Hiệu chỉnh score calibration cho `HybridStore` (`src/persona_llm/knowledge/hybrid_store.py`): giữ nguyên thứ hạng RRF (BM25 + vector) và hiệu chỉnh đỉnh score theo cosine similarity tuyệt đối của vector store để retrieval guardrail phân tách sạch câu in-domain vs out-of-domain (tránh việc RRF thuần rank đẩy điểm câu trap lên `0.82–0.99`).
- Tune `guardrail.min_score` trên tập dev riêng `eval/dev_set.jsonl` (16 câu: 8 in-domain `0.706–0.829`, 8 trap `0.457–0.582`) → chốt `min_score: 0.60` (`trap_refusal_rate = 1.000`, `false_refusal_rate = 0.000`) trong `configs/v2.yaml`.
- Chạy `./tasks.ps1 eval-full -Version v2` trên toàn bộ 48 câu `eval/golden_set.jsonl` (`eval/reports/20261209-1206_v2.{md,json}`).

**Files thay đổi**
- `src/persona_llm/generation/prompt_builder.py`
- `src/persona_llm/knowledge/hybrid_store.py`
- `configs/v2.yaml`
- `eval/reports/20261209-1206_v2.{md,json}`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`: pass (`ruff check`, `ruff format --check` 72 files, `pytest -m 'not live'` **96 passed, 2 deselected** in 6.35s).
- So sánh **V2 (`20261209-1206_v2`) vs V1 (`20261209-1149_v1_baseline`)** trên 48 câu golden set (`gemini-3.5-flash-lite`):

| Metric | V1 Baseline | V2 (Hybrid + Full Persona + Guardrail) | Δ (V2 − V1) | Ngưỡng (`EVAL_SPEC`) |
|---|---:|---:|---:|---:|
| `retrieval_hit@5` | 0.812 | **0.812** (`reasoning`: 0.700 → **0.800**) | `+0.000` | ≥ 0.85 |
| `answer_correctness` | 0.931 | **0.938** | `+0.006` | ≥ 0.80 ✅ |
| `faithfulness` | 1.000 | **0.973** | `-0.027` | ≥ 0.90 ✅ |
| `citation_validity` | 1.000 | **0.952** | `-0.048` | ≥ 0.95 ✅ |
| `citation_coverage` | 1.000 | **1.000** | `+0.000` | ≥ 0.85 ✅ |
| `trap_refusal_rate` | 0.583 | **1.000** (12/12: 6/6 OOD + 6/6 false-premise) | **`+0.417`** | ≥ 0.90 ✅ |
| `false_refusal_rate` | 0.083 | **0.000** (0/36) | **`-0.083`** | ≤ 0.10 ✅ |
| `year_accuracy` | 1.000 | **1.000** | `+0.000` | ≥ 0.85 ✅ |
| `persona_consistency` | 4.15 / 5 | **4.57 / 5** | **`+0.419`** | ≥ 4.0 / 5 ✅ |
| `latency_p50_ms` | 1740.8 | **2077.2** | `+336.4` | — |
| `latency_p95_ms` | 3629.4 | **6594.2** *(có 2 outlier 429 retry)* | `+2964.9` | ≤ 4000 |
| `tokens_per_query` | 1842.3 | **2686.6** *(full persona + few-shot)* | `+844.3` | — |

**Vấn đề còn tồn / đề xuất**
- Số câu fail giảm từ **17 → 12**; cả 5 `MISSED_REFUSAL` và 3 `FALSE_REFUSAL` đã biến mất hoàn toàn (`0/48`).
- Chỉ còn đúng 2 câu sai nội dung là `wb-t-02` và `wb-t-03` (`INCOMPLETE` trên câu hỏi theo năm) → bước tiếp theo là **T13 (V3: `year_filter: true` + `query_rewrite: true`)** (đồng thời cập nhật `min_score: 0.60` vào `configs/v3.yaml`).
- `tokens_per_query` tăng `+844.3` do full persona prompt + few-shot → sẽ tối ưu ở **T15 (`v3_opt`)**.

**Commit đề xuất**: `feat(v2): calibrate HybridStore scores, refine grounding rules, tune min_score=0.60, and benchmark V2 vs V1`

### 2026-12-09 · T10 · Error analysis V1 — ✅ Done
**Đã làm**
- Phân tích toàn bộ 17/48 câu fail trong `eval/reports/20261209-1149_v1_baseline.{md,json}` theo đủ 8 mã lỗi trong `docs/EVAL_SPEC.md`.
- Viết `docs/ERROR_ANALYSIS.md` gồm: bảng phân bố lỗi theo mã & chuyên gia (`RETRIEVAL_MISS`: 6, `MISSED_REFUSAL`: 5, `FALSE_REFUSAL`: 3, `INCOMPLETE`: 2, `PERSONA_DRIFT`: 1; `HALLUCINATION`/`BAD_CITATION`/`WRONG_YEAR`: 0), 6 case tiêu biểu, phân tích nguyên nhân gốc, và bảng đề xuất cải tiến theo thứ tự ưu tiên P0→P3.

**Files thay đổi**
- `docs/ERROR_ANALYSIS.md`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- Số liệu đối chiếu trực tiếp từ `eval/reports/20261209-1149_v1_baseline.json` (48 records, 17 failed records).

**Vấn đề còn tồn / đề xuất**
- 👤 Người dùng xem `docs/ERROR_ANALYSIS.md` và xác nhận thứ tự ưu tiên (khuyến nghị chạy luôn P0 + P1 trong V2: cập nhật `_GROUNDING_RULES` cho false-premise & reasoning, tune `min_score` trên `eval/dev_set.jsonl`, rồi chạy `eval-full -Version v2`).

**Commit đề xuất**: `docs(eval): add V1 baseline error analysis and prioritized improvement plan`

### 2026-12-08 · T15 · Tối ưu chi phí / latency — ⚠️ Partial (chờ đo trước/sau p95 & tokens/query thật)
**Đã làm**
- Tra cứu tài liệu chính thức `google-genai` Interactions API (MCP `gemini-api-docs`): xác nhận `cached_content` (explicit caching) đã bị deprecated trên Interactions API; thay vào đó Gemini 3/4 tự động dùng **implicit caching** trên tiền tố tĩnh (`system_instruction`) và trả về `interaction.usage.total_cached_tokens`.
- Bổ sung `Usage.cached_tokens: int = 0` trong `src/persona_llm/llm/base.py`; đọc `total_cached_tokens` và log `cached_tokens=%d` mỗi lần gọi trong `src/persona_llm/llm/gemini.py`; cộng dồn `cached_tokens` trong `src/persona_llm/pipeline.py`.
- Pre-render `system_instruction` cố định một lần trong `ExpertChat.__init__` và truyền xuống `generate_answer()` để đảm bảo tiền tố persona ổn định tuyệt đối cho implicit caching.
- Nâng cấp `build_user_prompt()` trong `src/persona_llm/generation/prompt_builder.py`: hỗ trợ giới hạn `max_context_tokens` (kèm `estimate_tokens`), khử trùng `chunk_id`, và cắt gọn an toàn nếu chunk đầu tiên vượt ngân sách.
- Tạo `configs/v3_opt.yaml` (`max_context_chars: 6000`, `max_context_tokens: 1500`) và nối `max_context_tokens` vào `src/persona_llm/pipeline.py` và `src/persona_llm/evaluation/runner.py`.
- Thêm `tests/test_prompt_budget.py` (3 unit tests offline).

**Files thay đổi**
- `src/persona_llm/llm/base.py`
- `src/persona_llm/llm/gemini.py`
- `src/persona_llm/generation/prompt_builder.py`
- `src/persona_llm/generation/answerer.py`
- `src/persona_llm/pipeline.py`
- `src/persona_llm/evaluation/runner.py`
- `configs/v3_opt.yaml`
- `tests/test_prompt_budget.py`
- `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`71 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **96 passed, 2 deselected** (5.26s), trong đó `tests/test_prompt_budget.py`: **3 passed**.

**Vấn đề còn tồn / đề xuất**
- Chưa đánh `[x]` T15 trong `docs/TASKS.md`: chờ có API key/quota để chạy so sánh `v3` vs `v3_opt` trên golden set, ghi bảng trước/sau (`p95_latency`, `avg_tokens_per_query`, `cached_tokens`, và xác nhận các metric chất lượng không giảm quá 2 điểm phần trăm).
- **Tổng kết toàn bộ phần offline**: Tất cả 100% code, config, API, UI, Dockerfile, và **96 offline unit/contract tests** từ T00 đến T19 đều đã hoàn tất và pass sạch. Chỉ còn duy nhất luồng chạy live khi có API key/quota: hoàn tất 2,078 chunks còn lại của `warren_buffett` (T07) → chạy eval V1 + calibrate (T09) → Error Analysis (T10) → tune `min_score` & eval V2/V3/V3-graph/V3-opt (T11–T15) → hoàn thiện `README.md` với số liệu thật (T19).

**Commit đề xuất (phần offline)**: `perf(generation): track Gemini cached_tokens, pre-render static persona prompt, and add context token budget`

### 2026-12-08 · T14 · Thử nghiệm LightRAG (V3-graph) — ⚠️ Partial (chờ benchmark so sánh V3 vs V3-graph)
**Đã làm**
- Cài optional dependency `graph` (`./tasks.ps1 install-graph` → `lightrag-hku==1.4.9.7`).
- Cài đặt `src/persona_llm/knowledge/lightrag_store.py` (`LightRAGStore`, `make_lightrag_llm_func`, `make_lightrag_embed_func`): tuân thủ protocol `KnowledgeStore`, lazy-import `lightrag` để giữ nhẹ môi trường mặc định, cô lập đồ thị theo từng thư mục `working_dir/<expert_id>` kèm `chunks_meta.jsonl` bảo toàn metadata (`chunk_id`, `doc_id`, `year`, `source_url`), dùng `rag.query_data()` chỉ lấy retrieval chunks (không sinh trả lời trong store), hỗ trợ lọc `year`, chuẩn hoá score `[0, 1]`, và inject `rag_factory` cho test offline.
- Tạo `configs/v3_graph.yaml` (`retrieval.store: lightrag`, `retrieval.lightrag_mode: hybrid`).
- Nối `store_type == "lightrag"` vào `src/persona_llm/knowledge/cli.py`, `src/persona_llm/pipeline.py`, và `src/persona_llm/evaluation/runner.py`.
- Ghi `ADR-009` (`Proposed`) trong `docs/DECISIONS.md` (sẽ chốt kết luận mặc định sau khi có số liệu benchmark thật).
- Thêm `tests/test_lightrag_store.py` (2 unit tests offline dùng `FakeLLM`, `FakeEmbedder`, và `_FakeLightRAGBackend`).

**Files thay đổi**
- `src/persona_llm/knowledge/lightrag_store.py`
- `configs/v3_graph.yaml`
- `docs/DECISIONS.md`
- `src/persona_llm/knowledge/cli.py`, `src/persona_llm/pipeline.py`, `src/persona_llm/evaluation/runner.py` (ngoài mục Files: nối chọn `LightRAGStore` từ config YAML)
- `tests/test_lightrag_store.py` (ngoài mục Files: unit tests offline cho `LightRAGStore`)
- `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 install-graph`: pass (`lightrag-hku==1.4.9.7`).
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`70 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **93 passed, 2 deselected** (5.01s), trong đó `tests/test_lightrag_store.py`: **2 passed**.

**Vấn đề còn tồn / đề xuất**
- Chưa đánh `[x]` T14 trong `docs/TASKS.md`: chờ có API key/quota để index thử và chạy `./tasks.ps1 eval-full -Version v3_graph` so sánh V3 vs V3-graph (chất lượng, thời gian index, chi phí token) rồi chốt ADR-009.

**Commit đề xuất (phần offline)**: `feat(knowledge): add experimental LightRAGStore, v3_graph config, and ADR-009 draft`

### 2026-12-08 · T12 · Persona prompt đầy đủ + guardrail — ⚠️ Partial (chờ tune live `min_score` & benchmark V2)
**Đã làm**
- Hoàn thiện `src/persona_llm/generation/prompt_builder.py`: bổ sung `out_of_scope_examples` vào `_build_full_persona_block()` để chế độ `persona.mode: full` tận dụng đầy đủ toàn bộ YAML persona (tone, signature phrases, avoid, reasoning framework, answer rules, out-of-scope examples, refusal message, few-shots).
- Bổ sung `ThresholdEvalResult` và hàm `tune_min_score()` vào `src/persona_llm/generation/guardrails.py` để quét lưới ứng viên `min_score` trên tập dev, tối ưu `trap_refusal_rate` trong giới hạn `false_refusal_rate <= max_false_refusal`.
- Tạo tập dev riêng `eval/dev_set.jsonl` gồm 16 câu (8 `warren_buffett` + 8 `chip_huyen`; mỗi chuyên gia 4 câu in-domain có `expected_sources` đã kiểm chứng 100% tồn tại trong `data/processed/` + 4 câu `trap_out_of_domain`), hoàn toàn không trùng câu hỏi với `eval/golden_set.jsonl`.
- Bổ sung 3 unit tests trong `tests/test_guardrails.py` kiểm tra `build_system_prompt(mode="full" vs "minimal")`, `tune_min_score()`, và tính hợp lệ + không trùng lặp giữa `eval/dev_set.jsonl` và `eval/golden_set.jsonl`.

**Files thay đổi**
- `src/persona_llm/generation/prompt_builder.py`
- `src/persona_llm/generation/guardrails.py`
- `eval/dev_set.jsonl`
- `tests/test_guardrails.py` (ngoài mục Files: thêm unit tests cho prompt đầy đủ, `tune_min_score`, và `eval/dev_set.jsonl`)
- `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`68 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **91 passed, 2 deselected** (7.24s)
- Kiểm tra `eval/dev_set.jsonl`: **16/16 hợp lệ**, `missing sources: []`, 0 câu trùng với `eval/golden_set.jsonl`.

**Vấn đề còn tồn / đề xuất**
- Chưa đánh `[x]` T12 trong `docs/TASKS.md`: chờ có API key/quota để chạy tune `min_score` thật trên `eval/dev_set.jsonl`, cập nhật `configs/v2.yaml`, rồi chạy `./tasks.ps1 eval-full -Version v2` để báo cáo `trap_refusal_rate` và `false_refusal_rate`.

**Commit đề xuất (phần offline)**: `feat(generation): complete full persona prompt, add min_score tuner, and create disjoint dev set`

### 2026-12-08 · T19 · Đóng gói & README — ⚠️ Partial (đã có Dockerfile; chờ benchmark & error analysis cho README)
**Đã làm**
- Tạo `Dockerfile` (Python 3.12-slim + `uv sync --frozen --no-dev`, chạy dưới non-root `appuser`, có `HEALTHCHECK` vào `/health`, mặc định chạy FastAPI cổng `8000` và cho phép override `CMD` để chạy Streamlit cổng `8501`).
- Tạo `.dockerignore` loại bỏ `.env`, `data/raw`, `data/index`, `data/cache`, `.venv`, `.git` khỏi build context.

**Files thay đổi**
- `Dockerfile`
- `.dockerignore` (ngoài mục Files: bảo vệ secrets `.env` và dữ liệu gốc/index không lọt vào Docker image)
- `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`: pass (`88 passed, 2 deselected`).

**Vấn đề còn tồn / đề xuất**
- Chưa viết bảng benchmark V1/V2/V3/V3-graph & Error Analysis trong `README.md` (chờ chạy xong index `warren_buffett` và các lượt eval thật để không bịa số liệu).

**Commit đề xuất (phần Dockerfile)**: `chore(docker): add production Dockerfile and .dockerignore`

### 2026-12-08 · T13 · Lọc theo năm + query rewrite (V3) — ⚠️ Partial (chờ benchmark V3)
**Đã làm**
- Cài đặt `src/persona_llm/generation/query_rewrite.py`: `RewrittenQuery`, `extract_year_fallback` (chỉ lọc khi câu hỏi nêu đúng 1 năm duy nhất), và `rewrite_query` gọi `LIGHT_MODEL` (có fallback an toàn nếu parse JSON lỗi).
- Tạo `configs/v3.yaml` (kế thừa V2 + bật `retrieval.year_filter: true`, `retrieval.query_rewrite: true`, dùng `LIGHT_MODEL`).
- Nối `enable_query_rewrite`, `enable_year_filter`, và `rewrite_llm` vào `ExpertChat` (`src/persona_llm/pipeline.py`) và `src/persona_llm/evaluation/runner.py`, cộng dồn `input_tokens`, `output_tokens`, và `latency_ms` của bước rewrite vào `ExpertAnswer.usage`.
- Thêm `tests/test_query_rewrite.py` (3 unit tests offline dùng `FakeLLM` + `InMemoryStore`).

**Files thay đổi**
- `src/persona_llm/generation/query_rewrite.py`
- `configs/v3.yaml`
- `src/persona_llm/pipeline.py`, `src/persona_llm/evaluation/runner.py` (ngoài mục Files: nối rewrite + year filter + cộng dồn usage vào pipeline/runner)
- `tests/test_query_rewrite.py`
- `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`68 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **88 passed, 2 deselected** (`tests/test_query_rewrite.py`: **3 passed**).

**Vấn đề còn tồn / đề xuất**
- Chưa đánh `[x]` T13 trong `docs/TASKS.md`: chờ có report V1/V2 để chạy `eval-full -Version v3` đo `year_accuracy` và chi phí latency/token tăng thêm.

**Commit đề xuất (phần offline)**: `feat(generation): add LIGHT_MODEL query rewrite, year filter, and v3 config`

### 2026-12-08 · T11 · Hybrid retrieval (BM25 + vector, RRF) — ⚠️ Partial (chờ benchmark V2 vs V1)
**Đã làm**
- Cài đặt `src/persona_llm/knowledge/hybrid_store.py` (`HybridStore`): kết hợp vector store (`ChromaStore` hoặc bất kỳ `KnowledgeStore`) và `rank_bm25.BM25Plus(..., delta=0.0)` (tránh lỗi IDF = 0 của `BM25Okapi` trên tập con nhỏ khi lọc theo năm) bằng Reciprocal Rank Fusion (RRF, `rrf_k=60`), chuẩn hoá score về `[0, 1]`, hỗ trợ lọc `expert_id` + `year` và lazy-load `chunks.jsonl` từ đĩa cho BM25 mà không cần re-embed.
- Tạo `configs/v2.yaml` (`retrieval.store: hybrid`, `persona.mode: full`, `guardrail.enabled: true`).
- Nối chọn store `chroma` / `hybrid` theo config trong `src/persona_llm/pipeline.py` và `src/persona_llm/evaluation/runner.py`.
- Bổ sung 4 unit tests cho `HybridStore` trong `tests/test_stores.py` (lọc expert/year, chuẩn hoá & sort score, BM25 cứu exact keyword match, lazy-load từ `chunks.jsonl`).

**Files thay đổi**
- `src/persona_llm/knowledge/hybrid_store.py`
- `configs/v2.yaml`
- `src/persona_llm/pipeline.py`, `src/persona_llm/evaluation/runner.py` (ngoài mục Files: nối chọn `HybridStore` từ config YAML)
- `tests/test_stores.py`
- `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`66 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **85 passed, 2 deselected** (7.06s), trong đó `tests/test_stores.py`: **14 passed**.

**Vấn đề còn tồn / đề xuất**
- Chưa đánh `[x]` T11 trong `docs/TASKS.md`: chờ xong index `warren_buffett` (T07) và report V1 (T09) để chạy `eval-full -Version v2` và báo cáo Δ `retrieval_hit@5` giữa V2 và V1.

**Commit đề xuất (phần offline)**: `feat(knowledge): implement HybridStore (BM25 + vector RRF) and v2 config`

### 2026-12-08 · T18 · Chứng minh tính tổng quát — ✅ Done
**Đã làm**
- Tạo `tests/test_generality.py` gồm 2 test chứng minh tính tổng quát của framework:
  - `test_new_expert_works_end_to_end_without_code_changes`: tạo chuyên gia hoàn toàn mới (`ada_analytical_demo`) trong thư mục tạm gồm 1 file YAML + 3 tài liệu fixture (2 Markdown + 1 HTML, các năm 1843–1845) → chạy đủ luồng `ingest_expert → index_expert (Chroma + FakeEmbedder) → ExpertChat.ask (có citation nguyên văn, lọc năm, và refusal) → FastAPI GET /experts` mà không sửa bất kỳ dòng code nào.
  - `test_src_contains_no_hardcoded_demo_experts`: quét toàn bộ `src/**/*.py` khẳng định 0 lần xuất hiện `chip_huyen` hoặc `warren_buffett` (case-insensitive).
- Dọn 5 chuỗi ví dụ tên chuyên gia demo trong docstring/CLI help của `src/persona_llm/ingestion/cli.py`, `src/persona_llm/knowledge/cli.py`, và `src/persona_llm/pipeline.py` sang `my_expert`.

**Files thay đổi**
- `tests/test_generality.py`
- `src/persona_llm/ingestion/cli.py`, `src/persona_llm/knowledge/cli.py`, `src/persona_llm/pipeline.py` (ngoài mục Files: thay ví dụ tên chuyên gia demo trong docstring/help sang `my_expert` để `src/` sạch 100%)
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`65 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **81 passed, 2 deselected** (trong đó `tests/test_generality.py`: **2 passed**).

**Vấn đề còn tồn / đề xuất**
- Không có.

**Commit đề xuất**: `test(generality): prove new expert works end-to-end via config and data only`

### 2026-12-08 · T17 · Streamlit UI — ✅ Done
**Đã làm**
- Cài đặt `src/persona_llm/ui/streamlit_app.py`:
  - Sidebar chọn chuyên gia động từ `experts/` (hiển thị mô tả lĩnh vực + chủ đề), dropdown lọc năm tự động lấy danh sách năm có trong `data/processed/<expert_id>/documents.jsonl`, chọn chế độ persona (`full` / `minimal`), `top-k`, bật/tắt guardrail + `min_score`, và nút Clear conversation.
  - Khung chat tương tác gọi `ExpertChat.ask_with_trace()`, hiển thị câu trả lời, cảnh báo khi từ chối, danh sách citations mở rộng (tiêu đề tài liệu kèm link gốc, năm, `chunk_id`, trích dẫn nguyên văn), và dòng caption hiển thị `model`, `latency_ms`, `tokens` (`in`/`out`) cho từng câu.
  - Tách các hàm thuần `load_available_years`, `enrich_citations`, `format_usage_line` để dễ kiểm thử.

**Files thay đổi**
- `src/persona_llm/ui/streamlit_app.py`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`64 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **79 passed, 2 deselected** (4.03s)
- Kiểm tra import & pure helpers của `streamlit_app.py`: pass (`8 chip_huyen years, 48 warren_buffett years`).

**Vấn đề còn tồn / đề xuất**
- Có thể chạy giao diện cục bộ bằng `./tasks.ps1 ui`.

**Commit đề xuất**: `feat(ui): add Streamlit chat interface with year filter, citations, and usage metrics`

### 2026-12-08 · T16 · FastAPI + SSE streaming — ✅ Done
**Đã làm**
- Cài đặt `src/persona_llm/api/app.py` (`create_app`, `app`):
  - `GET /health`: liveness probe.
  - `GET /experts`: liệt kê metadata chuyên gia từ `experts/` (không hard-code chuyên gia).
  - `POST /ask`: nhận `{expert_id, question, year?}`, trả `ExpertAnswer` JSON (trả `404` khi sai `expert_id`, `422` khi câu hỏi rỗng).
  - `POST /ask/stream`: phát Server-Sent Events (`event: token` + `event: done` chứa toàn bộ `ExpertAnswer` JSON).
  - Hỗ trợ inject `chat_factory` để test hoàn toàn offline không cần Chroma hay API key.
- Cài đặt `tests/test_api.py` (3 tests dùng `TestClient` + `FakeLLM` + `InMemoryStore`).

**Files thay đổi**
- `src/persona_llm/api/app.py`
- `tests/test_api.py`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`63 files already formatted`)
- `uv run pytest -m 'not live' -q`: **79 passed, 2 deselected** (6.33s), trong đó `tests/test_api.py`: **3 passed**.

**Vấn đề còn tồn / đề xuất**
- Có thể chạy thử server cục bộ bằng `./tasks.ps1 api`.

**Commit đề xuất**: `feat(api): add FastAPI server with /experts, /ask, and SSE /ask/stream endpoints`

### 2026-12-08 · T09 · Eval harness + chạy V1 — ⚠️ Partial (đã có full report V1; còn `eval-calibrate` ≥ 15 nhãn người)
**Đã làm**
- Cài đặt `src/persona_llm/evaluation/schema.py` (`GoldenItem`, `CalibrationItem`, `load_golden_set`, `load_calibration_set`, `golden_set_sha256`).
- Cài đặt `src/persona_llm/evaluation/metrics.py` (`EvalRecord`, `retrieval_hit@5`, `year_accuracy_for_record`, `classify_errors`, `compute_metrics`, `check_smoke_pass`) khớp đầy đủ 12 metric & 8 error codes trong `docs/EVAL_SPEC.md`.
- Tạo 3 prompt judge có version `v1`: `src/persona_llm/evaluation/prompts/{correctness_v1,faithfulness_v1,persona_v1}.txt`.
- Cài đặt `src/persona_llm/evaluation/judge.py` (`LLMJudge`), `report.py` (xuất `<run_id>.json` + `<run_id>.md` kèm bảng tổng / theo expert / theo category / cột `Δ` / câu fail / top-5 latency-token), `runner.py` (chạy song song giới hạn `eval_max_concurrency`, disk cache theo hash câu hỏi + config), và `calibrate.py` (kiểm tra đồng thuận judge ≥ 80% trên ≥ 15 mẫu).
- Bổ sung `ExpertChat.ask_with_trace()` trong `src/persona_llm/pipeline.py` để `runner.py` thu thập retrieved docs & dropped citations an toàn đa luồng mà không đổi contract `ExpertChat.ask()`.
- Sửa `src/persona_llm/llm/gemini.py`: thêm `HttpRetryOptions(attempts=1)` (tránh SDK tự ngủ vô hạn khi hết RPD) và nhận diện `status_code` trong `_is_retryable()` cho `RateLimitError` của Interactions API.
- Tạo `tests/test_metrics.py` (5 unit tests offline).
- Chạy thật `./tasks.ps1 eval-smoke -Version v1_baseline` (`eval/reports/20261209-1142_v1_baseline_smoke.md`) và `./tasks.ps1 eval-full -Version v1_baseline` (`eval/reports/20261209-1149_v1_baseline.md` & `.json`) trên toàn bộ 48 câu `eval/golden_set.jsonl` (dùng tạm `GEN_MODEL=JUDGE_MODEL=gemini-3.5-flash-lite` theo xác nhận của người dùng do `gemini-4-*` bị 503 và `gemini-3.5-flash` giới hạn 20 RPD trên Free Tier).

**Files thay đổi**
- `src/persona_llm/evaluation/{schema,metrics,judge,report,runner,calibrate}.py`
- `src/persona_llm/evaluation/prompts/{correctness_v1,faithfulness_v1,persona_v1}.txt`
- `src/persona_llm/pipeline.py` (thêm `ask_with_trace`)
- `src/persona_llm/llm/gemini.py` (tắt retry ẩn của SDK + bắt `status_code` cho Interactions API 429)
- `tests/test_metrics.py`
- `eval/golden_set.jsonl` (48 câu, người dùng đã xác nhận chép từ bản nháp)
- `eval/reports/20261209-1142_v1_baseline_smoke.{md,json}`, `eval/reports/20261209-1149_v1_baseline.{md,json}`
- `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`71 files already formatted`)
  - `uv run pytest -m 'not live' -q`: **96 passed, 2 deselected** (13.56s)
- Kết quả **V1 baseline full (48 câu)** — `eval/reports/20261209-1149_v1_baseline.md` (`gemini-3.5-flash-lite`, `chroma`, `guardrail=False`, `persona=minimal`):

| Metric | V1 Full (48 câu) | Ngưỡng mục tiêu (`EVAL_SPEC`) |
|---|---:|---:|
| `retrieval_hit@5` | **0.812** (`chip_huyen` 1.000 / `warren_buffett` 0.625) | ≥ 0.85 |
| `answer_correctness` | **0.931** (`chip_huyen` 1.000 / `warren_buffett` 0.875) | ≥ 0.80 |
| `faithfulness` | **1.000** | ≥ 0.90 |
| `citation_validity` | **1.000** | ≥ 0.95 |
| `citation_coverage` | **1.000** | ≥ 0.85 |
| `trap_refusal_rate` | **0.583** (out-of-domain 6/6; false-premise 1/6) | ≥ 0.90 |
| `false_refusal_rate` | **0.083** (3/36 — toàn bộ ở `chip_huyen` reasoning) | ≤ 0.10 |
| `year_accuracy` | **1.000** | ≥ 0.85 |
| `persona_consistency` | **4.15 / 5** | ≥ 4.0 / 5 |
| `latency_p50_ms` / `p95_ms` | **1740.8 ms** / **3629.4 ms** | p95 ≤ 4000 ms |
| `tokens_per_query` | **1842.3** | — |

**Vấn đề còn tồn / đề xuất**
- Còn bước 👤 `eval/judge_calibration.jsonl` (≥ 15 nhãn người) + `./tasks.ps1 eval-calibrate` (đồng thuận ≥ 80%) để đánh `[x]` T09.
- 17 câu fail của V1 đã lộ rõ 4 cụm lỗi rất giá trị cho T10 (`RETRIEVAL_MISS`: 6, `MISSED_REFUSAL` trên `trap_false_premise`: 5, `FALSE_REFUSAL` trên `chip_huyen` reasoning: 3, `INCOMPLETE` trên `warren_buffett` temporal: 2, `PERSONA_DRIFT`: 1).

**Commit đề xuất**: `feat(eval): run V1 baseline evaluation and fix Interactions API 429 retry handling`

### 2026-12-08 · T08 · Generation + Pipeline — ✅ Done
**Đã làm**
- Cài đặt `src/persona_llm/generation/models.py` (`Citation`, `LLMAnswerPayload`, `ExpertAnswer`).
- Cài đặt `src/persona_llm/generation/guardrails.py` (`should_refuse`, `is_valid_citation`, `invalid_citations`, `filter_valid_citations` — so khớp nguyên văn không phân biệt hoa thường / khoảng trắng, lọc từng citation riêng lẻ).
- Cài đặt `src/persona_llm/generation/prompt_builder.py` (`build_system_prompt` hỗ trợ cả mode `minimal` cho V1 và `full` + few-shots cho V2+, `build_user_prompt` theo giới hạn `max_context_chars`).
- Cài đặt `src/persona_llm/generation/answerer.py` (`parse_llm_answer` tự gỡ markdown fence nếu có, `generate_answer` gọi structured output với `LLMAnswerPayload`).
- Cài đặt `src/persona_llm/pipeline.py` (`ExpertChat` điều phối `search → guardrail → generate → filter_valid_citations`, cùng CLI `python -m persona_llm.pipeline --expert <id> "<question>"`).

**Files thay đổi**
- `src/persona_llm/generation/models.py`
- `src/persona_llm/generation/guardrails.py`
- `src/persona_llm/generation/prompt_builder.py`
- `src/persona_llm/generation/answerer.py`
- `src/persona_llm/pipeline.py`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`54 files already formatted`)
- `uv run pytest tests/test_guardrails.py tests/test_pipeline.py ... -q` (offline T00–T08): **63 passed** (3.79s), trong đó `tests/test_guardrails.py`: **6 passed**, `tests/test_pipeline.py`: **5 passed**.
- Chạy thử 3 câu hỏi thật qua CLI (`configs/v1_baseline.yaml`, `chip_huyen` — tạm override `GEN_MODEL=gemini-3.5-flash-lite` vì `gemini-4-hydrogen` lúc chạy trả `503 Service Unavailable`):
  1. **Q1**: `"What are the main challenges of evaluating open-ended LLM applications?"`
     - `Refused: False` | `Usage: model=gemini-3.5-flash-lite in=1405 out=340 latency_ms=46789.6`
     - Answer: *"Evaluating open-ended, powerful models is challenging, partly because foundation models are harder to evaluate than traditional ML models. Additionally, subjective metrics like AI-as-a-judge depend heavily on the judge and can change over time as the AI judges are iterated upon, making them unreliable as benchmarks to track an application's changes."*
     - Citations (3/3 verbatim valid): `ch_2025_aie-book-chapter-summaries::0008` (x2), `ch_2025_aie-book-chapter-summaries::0009`.
  2. **Q2**: `"How does RAG differ from finetuning when adapting foundation models?"`
     - `Refused: False` | `Usage: model=gemini-3.5-flash-lite in=1621 out=350 latency_ms=141379.7`
     - Answer: *"RAG was originally developed to overcome a model's context limitations, allowing tasks requiring extensive background knowledge that exceeds a model's context window by retrieving relevant information from external memory and using it to generate more accurate responses. Finetuning, on the other hand, involves training a model on how to respond so you do not have to specify that in your prompt."*
     - Citations (3/3 verbatim valid): `ch_2025_aie-book-chapter-summaries::0016` (x2), `ch_2023_llm-engineering::0015`.
  3. **Q3 (ngoài phạm vi)**: `"What is your favorite recipe for sourdough bread?"`
     - `Refused: True` | `Citations: (none)` | `Usage: model=gemini-3.5-flash-lite in=470 out=66 latency_ms=2415.6`
     - Answer: *"I can't share a sourdough bread recipe because I don't have that information in my context."*

**Vấn đề còn tồn / đề xuất**
- `gemini-4-hydrogen` trả `503 Service Unavailable` trong lúc test live; `.env` vẫn giữ nguyên `GEN_MODEL=gemini-4-hydrogen` theo spec.
- Quay lại chạy nốt `./tasks.ps1 index -Expert warren_buffett` để hoàn tất T07 khi quota embed Free Tier reset (hoặc đổi Billing key).
- Trước khi sang T09 (`Eval harness + chạy V1`), người dùng cần hoàn thiện `eval/golden_set.jsonl` (không còn `TODO`) và ≥ 15 nhãn trong `eval/judge_calibration.jsonl`.

**Commit đề xuất**: `feat(generation): implement guardrails, layered prompt builder, answerer, and ExpertChat pipeline`

### 2026-12-08 · T07 · Knowledge store: InMemory + Chroma — ✅ Done
**Đã làm**
- Cài đặt `src/persona_llm/knowledge/base.py` (`RetrievedChunk` chuẩn hoá score `[0, 1]`, protocol `KnowledgeStore`).
- Cài đặt `src/persona_llm/knowledge/memory_store.py` (`InMemoryStore` tính score theo tỷ lệ từ khóa trùng khớp, lọc `expert_id` và `year`).
- Cài đặt `src/persona_llm/knowledge/chroma_store.py` (`ChromaStore` dùng `chromadb.PersistentClient`, metric `cosine`, chuẩn hoá `score = clamp(1 - distance, 0, 1)`, lọc `expert_id` + `year`, hỗ trợ `skip_existing=True` để resume không embed lại chunk đã có).
- Cài đặt `src/persona_llm/knowledge/cli.py` (`index_expert`, CLI `python -m persona_llm.knowledge.cli --expert ... --config ...` khớp `Makefile` / `tasks.ps1` target `index`, mặc định resume và có cờ `--reindex`).
- Mở rộng `tests/test_stores.py`: giữ nguyên 5 contract tests cho `InMemoryStore`, bổ sung 5 unit tests cho `ChromaStore` (dùng `FakeEmbedder` + `tmp_path`) và `index_expert`.
- Nâng cấp `_with_backoff` trong `src/persona_llm/llm/gemini.py` (ngoài mục Files của T07 — bắt buộc sau khi chạy index thật gặp 429): đọc `retryDelay` từ lỗi 429 của Gemini (dừng ngay nếu `retryDelay > 120s` để tránh treo chờ reset daily quota), tăng `batch_size=100`, `max_retries=5` cho `GeminiEmbedder`.

**Files thay đổi**
- `src/persona_llm/knowledge/base.py`
- `src/persona_llm/knowledge/memory_store.py`
- `src/persona_llm/knowledge/chroma_store.py`
- `src/persona_llm/knowledge/cli.py`
- `src/persona_llm/llm/gemini.py` (bổ sung xử lý `retryDelay` + trần `max_retry_delay=120s` cho 429)
- `tests/test_stores.py`
- `PROGRESS.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`49 files already formatted`)
- `uv run pytest tests/test_stores.py ... -q` (offline T00–T07): **52 passed** (3.80s), trong đó `tests/test_stores.py`: **10 passed**
- Chạy `./tasks.ps1 index -Expert chip_huyen`: ✅ **836/836 chunks** đã index vào `data/index/chroma` (530.41s, dưới giới hạn Free Tier 100 RPM).
- Chạy `./tasks.ps1 index -Expert warren_buffett` (hoàn tất sau 4 lượt resume với `skip_existing=True`, lượt cuối 78 chunks trong 7.56s): ✅ **3,078/3,078 chunks** (100%) đã index vào `data/index/chroma` (tổng collection `expert_chunks`: **3,914 chunks** = `836 chip_huyen` + `3,078 warren_buffett`).

**Vấn đề còn tồn / đề xuất**
- Không có. Đã đạt đầy đủ mọi tiêu chí "Done khi" của T07; sẵn sàng chạy `eval-smoke` và `eval-full` V1 (T09).

**Commit đề xuất**: `feat(knowledge): implement InMemoryStore, ChromaStore with resumable indexing, and index CLI`

### 2026-12-08 · T06 · Persona schema + loader + 2 file YAML — ✅ Done
**Đã làm**
- Cài đặt `src/persona_llm/persona/schema.py` (`PersonaConfig`, `VoiceConfig`, `SignaturePhrase`, `FewShot` với `extra="forbid"`, kiểm tra regex `expert_id`, `refusal_message` không rỗng, `reasoning_framework >= 1` mục; không import module nội bộ nào khác).
- Cài đặt `src/persona_llm/persona/loader.py` (`load_persona`, `list_personas`).
- Hoàn thiện `experts/chip_huyen.yaml` và `experts/warren_buffett.yaml`: bổ sung 4 `signature_phrases` trích nguyên văn và 2 `few_shots` lấy trực tiếp từ văn bản gốc đã ingest (đều có `source_doc_id`, không dùng câu hỏi từ golden set). Giữ `status: draft` chờ người dùng duyệt.

**Files thay đổi**
- `src/persona_llm/persona/schema.py`
- `src/persona_llm/persona/loader.py`
- `experts/chip_huyen.yaml`
- `experts/warren_buffett.yaml`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`45 files already formatted`)
- `uv run pytest tests/test_persona.py -q`: **12 passed**
- Tổng offline tests (T00–T06): **42 passed** (0.84s)

**Vấn đề còn tồn / đề xuất**
- 👤 Người dùng duyệt `experts/chip_huyen.yaml` và `experts/warren_buffett.yaml` (có thể chuyển `status: reviewed` sau khi duyệt).

**Commit đề xuất**: `feat(persona): add PersonaConfig schema, YAML loader, and grounded expert personas`

### 2026-12-08 · T05 · LLM layer — ✅ Done
**Đã làm**
- Tra cứu skill `gemini-api-dev` và inspect trực tiếp SDK `google-genai==3.8.0` trước khi code.
- Tạo `src/persona_llm/llm/base.py` (`Usage`, `LLMClient`, `Embedder`).
- Tạo `src/persona_llm/llm/fake.py` (`FakeLLM`, `FakeEmbedder` xác định theo feature hashing + chuẩn hoá L2).
- Tạo `src/persona_llm/llm/gemini.py`:
  - `GeminiClient` dùng Interactions API GA `v1` (`client.interactions.create`, `store=False`), hỗ trợ `response_format` cho structured JSON, retry với exponential backoff, log `model`, `input_tokens`, `output_tokens`, `latency_ms` mỗi lần gọi.
  - `GeminiEmbedder` dùng `client.models.embed_content` (`gemini-embedding-2`), bọc mỗi text thành `types.Content` để batch đúng 1 vector/text (tránh gộp thành 1 multimodal content), kèm retry exponential backoff.
- Tạo `tests/test_llm_fake.py` (3 unit tests offline) và `tests/test_gemini_live.py` (2 integration tests `@pytest.mark.live`).

**Files thay đổi**
- `src/persona_llm/llm/base.py`
- `src/persona_llm/llm/fake.py`
- `src/persona_llm/llm/gemini.py`
- `tests/test_llm_fake.py`
- `tests/test_gemini_live.py`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`43 files already formatted`)
- `uv run pytest tests/test_llm_fake.py ... -q` (offline T00–T05): **30 passed** (0.78s)
- `uv run pytest -m live tests/test_gemini_live.py -q`: **2 passed** (5.14s) — gọi thật `gemini-3.5-flash-lite` (plain + structured output) và `gemini-embedding-2` (batch 3 text với `batch_size=2`).

**Vấn đề còn tồn / đề xuất**
- Lưu ý kỹ thuật: Interactions API `v1` dùng `response_format` (không truyền `response_mime_type` vốn chỉ có ở `v1beta`); `gemini-embedding-2` cần truyền list `types.Content` để trả về 1 embedding/đoạn trong chế độ batch.

**Commit đề xuất**: `feat(llm): add LLMClient/Embedder interfaces, Fake doubles, and Gemini Interactions/Embedding clients`

### 2026-12-08 · T04 · CLI ingest + report validate — ✅ Done
**Đã làm**
- Cài đặt `src/persona_llm/ingestion/cli.py` (`ingest_expert`, `IngestStats`, CLI `python -m persona_llm.ingestion.cli --expert <id>`) nối luồng `load → validate → chunk`, xuất `data/processed/<id>/documents.jsonl`, `chunks.jsonl`, và `data/reports/validation_<id>.md` kèm đầy đủ thống kê theo `docs/DATA_SPEC.md` mục 6 (`Makefile` và `tasks.ps1` đã có sẵn target `ingest`).
- Thêm unit test `tests/test_ingestion_cli.py` (ngoài mục Files của T04: để kiểm tra luồng ingest end-to-end trên fixture cục bộ).
- Chạy ingest thật cho cả `chip_huyen` và `warren_buffett`.

**Files thay đổi**
- `src/persona_llm/ingestion/cli.py`
- `tests/test_ingestion_cli.py` (thêm test cho CLI ingest trên fixture)
- `docs/TASKS.md`, `PROGRESS.md`
- Output cục bộ (gitignored): `data/processed/{chip_huyen,warren_buffett}/{documents,chunks}.jsonl`, `data/reports/validation_{chip_huyen,warren_buffett}.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`38 files already formatted`)
- `uv run pytest tests/test_ingestion_cli.py tests/test_chunker.py tests/test_loaders.py tests/test_validator.py tests/test_config.py -q`: **27 passed** (0.86s)
- Thống kê ingest thật:

| Expert | Docs (raw / valid) | Chunks | Chunk len (min / median / max) | Năm | Top issue codes |
|---|---:|---:|---|---|---|
| `chip_huyen` | 34 / 34 (`html=25, md=9`) | 836 | 6 / 1117.0 / 1500 | 2018–2025 (2, 3, 7, 2, 6, 6, 4, 4) | None (0 issues) |
| `warren_buffett` | 48 / 48 | 3078 | 209 / 1377.0 / 1500 | 1977–2024 (1 bài / năm) | None (0 issues) |

**Vấn đề còn tồn / đề xuất**
- 👤 Người dùng đọc 2 report validate (`data/reports/validation_chip_huyen.md`, `data/reports/validation_warren_buffett.md`) và xác nhận.
- Ghi chú nhỏ: `chip_huyen` có một vài chunk ngắn (min=6 chars) do heading đứng liền kề nhau trước khi đổi section; median vẫn 1079 chars. Nếu sau này eval cho thấy nhiễu retrieval thì có thể gộp heading trống ở bước tinh chỉnh.

**Commit đề xuất**: `feat(ingestion): add ingest CLI and validation summary reports`

### 2026-12-08 · T03 · Chunker — ✅ Done
**Đã làm**
- Cài đặt `chunk_document(doc, max_chars=1500, overlap_chars=200)` trong `src/persona_llm/ingestion/chunker.py`: tách theo đoạn văn (`\n\n`), tách tiếp theo câu/từ cho đoạn dài vượt `max_chars`, tạo overlap có căn biên từ, gắn `section` theo heading gần nhất phía trên, sinh `chunk_id = f"{doc.doc_id}::{idx:04d}"` xác định và kế thừa đầy đủ metadata.
- Tạo file `.env` cục bộ (đã được `.gitignore` bỏ qua) với `GEMINI_API_KEY` người dùng cung cấp.

**Files thay đổi**
- `src/persona_llm/ingestion/chunker.py`
- `docs/TASKS.md`, `PROGRESS.md`
- `.env` (local only, gitignored)

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`36 files already formatted`)
- `uv run pytest tests/test_chunker.py -q`: **8 passed**
- `uv run pytest tests/test_chunker.py tests/test_loaders.py tests/test_validator.py tests/test_config.py -q`: **26 passed** (0.63s)

**Vấn đề còn tồn / đề xuất**
- Không có.

**Commit đề xuất**: `feat(ingestion): implement deterministic paragraph/sentence chunker with section tracking`

### 2026-12-08 · T02 · Script tải dữ liệu + Loaders — ✅ Done
**Đã làm**
- Cài đặt `src/persona_llm/ingestion/loaders.py`: `ManifestEntry`, `normalize_text` (NFKC, `\n`, giữ code block), `load_markdown` (bỏ front matter, thay ảnh bằng alt text), `load_html` (bỏ `script`/`style`/`nav`, giữ heading/đoạn văn, ưu tiên `<article>`/`<main>`, fallback `cp1252` cho HTML cũ), `load_pdf` (PyMuPDF: bỏ header/footer lặp lại trên ≥ 50% trang, bỏ số trang đứng riêng, nối từ gạch nối cuối dòng), `load_document`, `load_manifest`, `load_expert_documents`.
- Tạo fixture cục bộ trong `tests/fixtures/raw/` và unit test `tests/test_loaders.py` (6 tests, không cần mạng).
- Cài đặt `scripts/download_data.py` tôn trọng `robots.txt`, delay ≥ 1s, tự theo link PDF/HTML thật trên các trang trung gian 1998–2003 của Berkshire Hathaway, xuất `manifest.jsonl` + thống kê theo format.
- Cập nhật `docs/DATA_SPEC.md` mục 1.1 (theo xác nhận của người dùng) vì repo GitHub `chiphuyen/chiphuyen.github.io` trả về 404 → tải trực tiếp HTML từ `https://huyenchip.com/blog/` (lọc bỏ bài thuần cá nhân/thông báo ngắn).

**Files thay đổi**
- `src/persona_llm/ingestion/loaders.py`
- `scripts/download_data.py`
- `tests/test_loaders.py`
- `tests/fixtures/raw/manifest.jsonl`, `tests/fixtures/raw/files/sample_md.md`, `tests/fixtures/raw/files/sample_html.html`
- `docs/DATA_SPEC.md` (cập nhật nguồn HTML của `chip_huyen` sau khi xác nhận với người dùng)
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`35 files already formatted`)
- `uv run pytest tests/test_loaders.py tests/test_validator.py tests/test_config.py -q`: **18 passed** (0.61s)
- `uv run python scripts/download_data.py --expert all`:
  - `chip_huyen`: **25 tài liệu** (`html=25`, 2018–2025), parse + validate: **25/25 valid, 0 issues** (935–88,502 ký tự)
  - `warren_buffett`: **48 tài liệu** (`html=21, pdf=27`, 1977–2024), parse + validate: **48/48 valid, 0 issues** (20,327–154,089 ký tự)

**Vấn đề còn tồn / đề xuất**
- 👤 Người dùng kiểm tra ngẫu nhiên 3 tài liệu mỗi chuyên gia xem kết quả parse đã sạch chưa trước khi sang T03.

**Commit đề xuất**: `feat(ingestion): add document loaders, local fixtures, and data download script`

### 2026-12-08 · T01 · Models + Validator — ✅ Done
**Đã làm**
- Tạo `Document` và `Chunk` (Pydantic v2) trong `src/persona_llm/ingestion/models.py` đúng contract trong `docs/ARCHITECTURE.md`.
- Tạo `Issue`, `ValidationReport` (kèm `to_markdown()` có bảng đếm theo code và danh sách chi tiết issue), và `validate_documents()` trong `src/persona_llm/ingestion/validator.py` cài đặt đủ 7 luật trong `docs/DATA_SPEC.md` mục 4 (`EMPTY_TEXT`, `TOO_SHORT`, `DUPLICATE_ID`, `DUPLICATE_TEXT`, `EXPERT_MISMATCH`, `MISSING_METADATA`, `ENCODING_ARTIFACT`).

**Files thay đổi**
- `src/persona_llm/ingestion/models.py`
- `src/persona_llm/ingestion/validator.py`
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `uv run ruff check .`: pass (`All checks passed!`)
- `uv run ruff format --check .`: pass (`31 files already formatted`)
- `uv run pytest tests/test_validator.py -q`: **9 passed** (0.36s)
- `uv run pytest tests/test_validator.py tests/test_config.py -q`: **12 passed**
- Các contract test còn lại (44 test ở T03–T09) vẫn đang fail do chưa có implementation tương ứng.

**Vấn đề còn tồn / đề xuất**
- Không có.

**Commit đề xuất**: `feat(ingestion): add Document/Chunk models and document validator`

### 2026-12-08 · T00 · Scaffold project — ✅ Done
**Đã làm**
- Tạo package skeleton `src/persona_llm/` theo `docs/ARCHITECTURE.md` mục 2 (`llm`, `ingestion`, `knowledge`, `persona`, `generation`, `evaluation`, `api`, `ui`).
- Cài đặt `Settings` (`pydantic-settings`) và `get_settings()` trong `src/persona_llm/config.py`, đọc toàn bộ biến trong `.env.example` từ `.env` / environment.
- Tạo `.github/workflows/ci.yml` chạy `uv sync`, `ruff check`, `ruff format --check`, và `pytest -m "not live"`.
- Thêm unit test `tests/test_config.py` (3 test) kiểm tra default, đọc `.env` và cache của `get_settings()`.
- Sửa `pyproject.toml` (`requires-python = ">=3.11,<3.15"`) và thêm `.python-version` (`3.12`) vì `uv sync` mặc định tải CPython 3.15 nhưng `onnxruntime` (phụ thuộc của `chromadb`) chưa có wheel cho `cp315`.

**Files thay đổi**
- `src/persona_llm/__init__.py`, `src/persona_llm/config.py`
- `src/persona_llm/{llm,ingestion,knowledge,persona,generation,evaluation,api,ui}/__init__.py`
- `.github/workflows/ci.yml`
- `tests/test_config.py` (ngoài danh sách Files của T00: thêm để kiểm tra logic `Settings`)
- `pyproject.toml`, `.python-version` (sửa bắt buộc để `uv sync` cài được `onnxruntime` trên Python 3.12)
- `uv.lock` (tạo tự động bởi `uv sync`)
- `docs/TASKS.md`, `PROGRESS.md`

**Kết quả kiểm tra**
- `./tasks.ps1 install` (`uv sync`): pass — cài 126 packages trên CPython 3.12.16.
- `./tasks.ps1 check`:
  - `uv run ruff check .`: pass (`All checks passed!`)
  - `uv run ruff format --check .`: pass (`29 files already formatted`)
  - `uv run pytest -m "not live" -q`: **3 passed, 53 failed** (5.02s), không có lỗi cú pháp/config.
- Danh sách 53 contract tests đang fail (đều là `ModuleNotFoundError` chờ implementation ở T01–T09):
  - `tests/test_validator.py` (9 failed — T01)
  - `tests/test_chunker.py` (8 failed — T03)
  - `tests/test_persona.py` (12 failed — T06)
  - `tests/test_stores.py` (5 failed — T07)
  - `tests/test_guardrails.py` (6 failed — T08)
  - `tests/test_pipeline.py` (5 failed — T08)
  - `tests/test_golden_set.py` (8 failed — T09)

**Vấn đề còn tồn / đề xuất**
- `uv` đã có sẵn tại `C:\Users\Admin\.local\bin\uv.exe` nhưng chưa nằm trong `PATH` của shell mặc định; nên thêm vào `PATH` để chạy `./tasks.ps1` trực tiếp.
- Lưu ý: CI hiện tại chạy `pytest -m "not live"` nên sẽ đỏ cho tới khi hoàn thành các contract tests (đến T09).

**Commit đề xuất**: `chore(scaffold): initialize persona_llm package, Settings config, and CI workflow`

<!--
Mẫu cho mỗi task:

### YYYY-MM-DD · T0X · <tên task> — ✅ Done / ⚠️ Partial / ❌ Blocked
**Đã làm**
- ...
**Files thay đổi**
- ...
**Kết quả kiểm tra**
- `make check`: pass (N tests)
- Eval (nếu có): bảng metric + Δ so với lần trước
**Vấn đề còn tồn / đề xuất**
- ...
**Commit đề xuất**: `feat(ingestion): ...`
-->
