# TASKS — Kế hoạch triển khai

> Quy ước: AI làm **task chưa xong đầu tiên**, mỗi lần 1 task. Đánh dấu `[x]` chỉ khi `check` pass và đạt mọi tiêu chí "Done khi". Lệnh viết dạng `make X` (Windows: `./tasks.ps1 X`).
> Ký hiệu 👤 = cần người dùng làm hoặc duyệt trước khi qua task tiếp theo.

---

## M0 — Khởi tạo

### [x] T00 · Scaffold project
- **Files**: `src/persona_llm/**/__init__.py`, `src/persona_llm/config.py`, `.github/workflows/ci.yml` (`pyproject.toml`, `tests/conftest.py` đã có sẵn, chỉ sửa nếu bắt buộc)
- **Việc**: `uv sync` chạy được; tạo package skeleton theo `ARCHITECTURE.md` mục 2; `Settings` đọc `.env` (các biến trong `.env.example`); CI chạy ruff + pytest.
- **Done khi**: `make check` chạy được (ruff pass; pytest được phép fail vì các contract test chưa có implementation, nhưng **không được lỗi cú pháp/config**). Ghi danh sách test đang fail vào PROGRESS.
- **Verify**: `make install && make check`

---

## M1 — Dữ liệu

### [x] T01 · Models + Validator
- **Files**: `ingestion/models.py`, `ingestion/validator.py`
- **Done khi**: `tests/test_validator.py` pass toàn bộ; `to_markdown()` có bảng đếm theo code.
- **Verify**: `uv run pytest tests/test_validator.py -q`

### [x] T02 · Script tải dữ liệu + Loaders
- **Files**: `scripts/download_data.py`, `ingestion/loaders.py`, `tests/test_loaders.py`, `tests/fixtures/raw/*`
- **Việc**: tải dữ liệu theo `DATA_SPEC.md` mục 1, ghi `manifest.jsonl`; loader cho markdown/html/pdf (pymupdf) + chuẩn hoá theo mục 3. Test loader dùng fixture nhỏ tự tạo (không cần mạng).
- **Done khi**: test loader pass; tải được dữ liệu thật cho cả 2 chuyên gia; in thống kê số file theo format.
- **Verify**: `make check && uv run python scripts/download_data.py --expert all`
- 👤 Người dùng kiểm tra ngẫu nhiên 3 tài liệu mỗi chuyên gia xem parse có sạch không.

### [x] T03 · Chunker
- **Files**: `ingestion/chunker.py`
- **Done khi**: `tests/test_chunker.py` pass.

### [x] T04 · CLI ingest + report validate
- **Files**: `ingestion/cli.py`, Makefile target `ingest`
- **Done khi**: `make ingest EXPERT=chip_huyen` và `EXPERT=warren_buffett` sinh `documents.jsonl`, `chunks.jsonl`, `validation_<id>.md` với thống kê theo `DATA_SPEC.md` mục 6. Dán thống kê vào PROGRESS.
- 👤 Người dùng đọc 2 report validate và xác nhận.

---

## M2 — Baseline end-to-end (V1)

### [x] T05 · LLM layer
- **Files**: `llm/base.py`, `llm/gemini.py`, `llm/fake.py`, `tests/test_llm_fake.py`, `tests/test_gemini_live.py` (`@pytest.mark.live`)
- **Việc**: `GeminiClient` (generate + structured output + đo usage/latency), `GeminiEmbedder` (batch, retry với backoff), `FakeLLM`, `FakeEmbedder` (vector xác định từ hash text). Tra docs Gemini hiện hành trước khi code.
- **Done khi**: `check` pass; `uv run pytest -m live tests/test_gemini_live.py` pass khi có API key.

### [x] T06 · Persona schema + loader + 2 file YAML
- **Files**: `persona/schema.py`, `persona/loader.py`, `experts/chip_huyen.yaml`, `experts/warren_buffett.yaml`
- **Việc**: hoàn thiện 2 YAML từ bản nháp. `few_shots` và `voice.signature_phrases` phải **trích từ văn bản gốc** (ghi `source_doc_id`). Không dùng câu hỏi trong golden set.
- **Done khi**: `tests/test_persona.py` pass; cả 2 YAML load được.
- 👤 Người dùng duyệt 2 file YAML.

### [x] T07 · Knowledge store: InMemory + Chroma
- **Files**: `knowledge/base.py`, `knowledge/memory_store.py`, `knowledge/chroma_store.py`, `tests/test_stores.py`, Makefile target `index`
- **Done khi**: test pass (Chroma test dùng `FakeEmbedder` + thư mục tạm); `make index EXPERT=...` chạy được cho cả 2 chuyên gia; `search` hỗ trợ lọc `expert_id` và `year`; score chuẩn hoá về [0, 1].

### [x] T08 · Generation + Pipeline
- **Files**: `generation/*.py`, `pipeline.py`
- **Done khi**: `tests/test_guardrails.py`, `tests/test_pipeline.py` pass; chạy thử 3 câu hỏi thật qua CLI nhỏ (`python -m persona_llm.pipeline --expert ... "question"`) và dán output vào PROGRESS.

### [ ] T09 · Eval harness + chạy V1
- **Files**: `evaluation/*.py`, `evaluation/prompts/*`, `configs/v1_baseline.yaml`, Makefile targets `eval-smoke`, `eval-full`, `eval-calibrate`
- **Việc**: cài đặt đúng metric trong `EVAL_SPEC.md`; runner chạy song song có giới hạn (tránh rate limit), cache kết quả theo (question, config hash) để chạy lại không tốn token; report theo mục 5.
- **Done khi**: `tests/test_golden_set.py`, `tests/test_metrics.py` pass; có report V1 trong `eval/reports/`.
- 👤 **Trước khi chạy**: người dùng đã điền xong golden set (không còn `TODO`) và ≥ 15 nhãn trong `judge_calibration.jsonl`. `make eval-calibrate` đạt ≥ 80% đồng thuận.

---

## M3 — Cải tiến dựa trên số liệu (V2, V3)
> Mỗi task: chạy `eval-full` trước/sau, ghi Δ vào PROGRESS. Nếu một thay đổi làm metric chính xấu đi thì báo cáo và đề xuất, không tự giấu.

### [x] T10 · Error analysis V1
- **Việc**: đọc report V1, phân loại mọi câu fail theo error taxonomy, viết `docs/ERROR_ANALYSIS.md` (bảng đếm theo code + 5 case tiêu biểu + giả thuyết nguyên nhân + đề xuất ưu tiên).
- 👤 Người dùng chọn hướng cải tiến ưu tiên.

### [x] T11 · Hybrid retrieval (BM25 + vector, RRF)
- **Files**: `knowledge/hybrid_store.py`, `configs/v2.yaml`
- **Done khi**: test pass; `retrieval_hit@5` V2 so với V1 được báo cáo.

### [x] T12 · Persona prompt đầy đủ + guardrail
- **Files**: `generation/prompt_builder.py`, `generation/guardrails.py`, `configs/v2.yaml`
- **Việc**: dùng đủ persona YAML + few-shot; tune `min_score` trên **tập dev riêng** (không phải golden set; tạo `eval/dev_set.jsonl` từ câu hỏi khác) để tránh overfit.
- **Done khi**: report V2 hoàn chỉnh; `trap_refusal_rate` và `false_refusal_rate` đều được báo cáo.

### [x] T13 · Lọc theo năm + query rewrite (V3)
- **Files**: `generation/query_rewrite.py`, `configs/v3.yaml`
- **Việc**: LIGHT_MODEL trích năm/chủ đề từ câu hỏi → filter `year`; rewrite câu hỏi cho retrieval. Đo thêm latency/token tăng bao nhiêu.
- **Done khi**: report V3; `year_accuracy` cải thiện hoặc có giải thích.

### [x] T14 · Thử nghiệm LightRAG (V3-graph)
- **Files**: `knowledge/lightrag_store.py`, `configs/v3_graph.yaml`, `docs/DECISIONS.md`
- **Việc**: implement `KnowledgeStore` bằng LightRAG (dùng Gemini cho LLM + embedding). So sánh V3 vs V3-graph trên cùng golden set: chất lượng, thời gian index, chi phí token. Ghi ADR kết luận có dùng làm mặc định hay không.

### [x] T15 · Tối ưu chi phí / latency
- **Việc**: tách phần persona/system cố định để tận dụng cache phía Gemini (tra docs xem Interactions API hỗ trợ caching thế nào); giới hạn token context; đo lại p95 và tokens/query.
- **Done khi**: bảng trước/sau trong PROGRESS; mọi metric chất lượng không giảm quá 2 điểm phần trăm.

---

## M4 — Sản phẩm & trình bày

### [x] T16 · FastAPI + SSE streaming
- **Files**: `api/app.py`, `tests/test_api.py`
- **Việc**: `GET /experts`, `POST /ask` (JSON), `POST /ask/stream` (SSE). Test dùng TestClient + FakeLLM.

### [x] T17 · Streamlit UI
- **Files**: `ui/streamlit_app.py`
- **Việc**: chọn chuyên gia, lọc năm (tuỳ chọn), chat, hiển thị citations (doc, năm, quote, link), latency + tokens mỗi câu.

### [x] T18 · Chứng minh tính tổng quát
- **Việc**: `tests/test_generality.py`: tạo một chuyên gia giả trong thư mục tạm (YAML + 3 tài liệu fixture) → ingest → ask chạy được mà không sửa code. Kiểm tra bằng grep rằng `src/` không chứa `chip_huyen` / `warren_buffett`.

### [x] T19 · Đóng gói & README
- **Files**: `Dockerfile`, `README.md`
- **Việc**: README tiếng Anh gồm: vấn đề, demo GIF/ảnh, kiến trúc (mermaid), cách thêm chuyên gia, bảng benchmark V1/V2/V3/V3-graph, Error Analysis (≥ 5 case), hạn chế, hướng phát triển, nguồn dữ liệu & bản quyền.
- 👤 Người dùng review lần cuối.
