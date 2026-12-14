# AGENTS.md — Luật chơi cho AI coding agent

> Đọc file này ĐẦU TIÊN ở mọi session. Nếu có mâu thuẫn giữa file này và yêu cầu trong chat, hỏi lại người dùng trước khi làm.

## 1. Project là gì
**Expert Persona LLM** — framework tổng quát mô phỏng *tri thức, cách lập luận và văn phong* của một chuyên gia dựa trên chính dữ liệu của chuyên gia đó. Thêm chuyên gia mới = thêm **1 file YAML persona + 1 thư mục dữ liệu**, KHÔNG sửa code.

Demo với 2 chuyên gia: `chip_huyen` (blog kỹ thuật ML/AI, Markdown) và `warren_buffett` (thư cổ đông Berkshire, HTML + PDF, nhiều năm).

Thứ tự đọc tài liệu trước khi code:
1. `docs/PRD.md` — mục tiêu, phạm vi, **NON-GOALS**
2. `docs/ARCHITECTURE.md` — module, interface, luật phụ thuộc
3. `docs/DATA_SPEC.md` — nguồn dữ liệu, schema, luật validate
4. `docs/EVAL_SPEC.md` — metric và ngưỡng pass
5. `docs/TASKS.md` + `PROGRESS.md` — đang ở task nào
6. `docs/DECISIONS.md` — các quyết định đã chốt (không tự ý đảo ngược)

## 2. Tech stack (KHÔNG tự ý thay)
| Hạng mục | Lựa chọn |
|---|---|
| Ngôn ngữ | Python 3.11+, type hints đầy đủ |
| Quản lý môi trường | `uv` (không dùng pip/requirements.txt) |
| LLM SDK | `google-genai` >= 3.5 (Interactions API: `client.interactions.create`). **CẤM** `google-generativeai` (deprecated) |
| Model sinh câu trả lời | `gemini-4-hydrogen` (đọc từ env `GEN_MODEL`) |
| Model nhẹ (rewrite/router) | `gemini-3.5-flash-lite` (env `LIGHT_MODEL`) |
| Model judge (eval) | `gemini-4-neon` + `gemini-decision-1` cho chấm yes/no, score (env `JUDGE_MODEL`, `DECISION_MODEL`) |
| Embedding | `gemini-embedding-2` (env `EMBED_MODEL`) |
| Vector store | ChromaDB (local, persistent) |
| Keyword search | `rank-bm25` |
| Graph RAG (thử nghiệm) | `lightrag-hku` — chỉ là một implementation của `KnowledgeStore`, không phải mặc định |
| Schema/config | Pydantic v2, pydantic-settings, YAML |
| API / UI | FastAPI (SSE streaming) / Streamlit |
| Test / lint | pytest, ruff |

**Model name có thể thay đổi.** Trước khi viết code gọi Gemini, PHẢI tra tài liệu Gemini API hiện hành (skill `gemini-api-dev` hoặc MCP `gemini-api-docs`). Không dùng model `gemini-2.5-*`, `gemini-2.0-*`, `gemini-1.5-*`. Model name chỉ đọc từ config/env, không hard-code rải rác.

## 3. Lệnh
Windows dùng `./tasks.ps1 <lệnh>`, Linux/macOS/CI dùng `make <lệnh>`.

| Lệnh | Việc làm | Tốn token? |
|---|---|---|
| `install` | `uv sync` (thêm LightRAG: `install-graph`) | Không |
| `check` | ruff lint + ruff format --check + pytest (bỏ test `live`) | **Không** — LLM luôn được mock |
| `ingest EXPERT=<id>` | load → validate → chunk → ghi `data/processed/<id>/` + report | Không |
| `index EXPERT=<id>` | embed + ghi vào Chroma | Có (embedding) |
| `eval-smoke` | chạy các câu `smoke: true` trong golden set | Ít |
| `eval-full` | chạy toàn bộ golden set, xuất `eval/reports/<run>.md` + `.json` | Có |
| `api` / `ui` | chạy FastAPI / Streamlit | Tuỳ |

## 4. Quy trình mỗi task
1. Đọc task **chưa xong đầu tiên** trong `docs/TASKS.md` và đọc `PROGRESS.md`.
2. Viết plan ngắn (3–7 bullet), gồm các file sẽ tạo/sửa. Chỉ sửa các file trong mục "Files" của task, trừ khi bắt buộc phải sửa thêm (khi đó ghi lý do vào PROGRESS).
3. Code + viết test cho logic mới (test viết trước càng tốt).
4. Chạy `check`. **Chỉ coi là xong khi `check` pass VÀ đạt mọi tiêu chí "Done khi" của task.**
5. Task có yêu cầu eval: chạy lệnh eval tương ứng, dán bảng số liệu vào PROGRESS.
6. Cập nhật `PROGRESS.md`: đã làm gì, kết quả (số liệu thật), vấn đề tồn đọng, task tiếp theo.
7. Đề xuất commit message theo Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`).
8. **Mỗi lần chỉ làm 1 task.** Xong thì dừng và báo cáo, không tự nhảy sang task sau.

## 5. Quy tắc code
- Tuân thủ **luật phụ thuộc** trong `docs/ARCHITECTURE.md` (VD: `ingestion` không import `generation`).
- Mọi lời gọi LLM/embedding đi qua `persona_llm.llm` (interface `LLMClient`, `Embedder`). Unit test dùng `FakeLLM` / `FakeEmbedder`, **không bao giờ gọi API thật**.
- Test cần gọi API thật phải gắn `@pytest.mark.live`; mặc định không chạy.
- Không có logic riêng cho từng chuyên gia trong code (không `if expert_id == "warren_buffett"`). Mọi khác biệt nằm trong YAML persona / metadata dữ liệu.
- Hàm public có docstring ngắn + type hints. Không dùng `print` để debug trong code chính, dùng `logging`.
- Secrets chỉ nằm trong `.env` (không commit). Cập nhật `.env.example` khi thêm biến mới.
- Mỗi lời gọi LLM phải log được: model, input/output tokens, latency_ms.

## 6. CẤM (vi phạm = task coi như fail)
- ❌ Sửa `eval/golden_set.jsonl` hoặc ngưỡng trong `docs/EVAL_SPEC.md`. (Chỉ người dùng được sửa. Thấy câu hỏi sai thì ghi vào PROGRESS để người dùng quyết định.)
- ❌ Xoá, skip, `xfail` test, hoặc nới lỏng assert cho dễ pass.
- ❌ Hard-code đáp án, nhận diện câu hỏi trong golden set, hoặc đưa nội dung golden set vào prompt/few-shot.
- ❌ Bịa số liệu eval, hoặc báo "đã pass" khi chưa chạy lệnh.
- ❌ Thêm dependency ngoài stack mà không ghi vào `docs/DECISIONS.md`.
- ❌ Commit dữ liệu gốc (`data/raw/`), file `.env`, hoặc thư mục Chroma.
- ❌ Đảo ngược quyết định trong `DECISIONS.md` mà không hỏi người dùng.
- ❌ Làm nhiều task trong một lần, hoặc refactor lan man ngoài phạm vi task.

## 7. Khi bị kẹt
- API lỗi / thiếu key / không tải được dữ liệu: dừng lại, ghi rõ lỗi vào PROGRESS, hỏi người dùng. Không tự tạo dữ liệu giả để thay dữ liệu thật.
- Spec mơ hồ hoặc mâu thuẫn: nêu 2–3 phương án kèm trade-off, hỏi người dùng chọn.
- Số liệu eval xấu đi sau khi sửa: báo cáo trung thực và phân tích nguyên nhân. Kết quả xấu nhưng trung thực vẫn có giá trị.
