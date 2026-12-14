# DECISIONS — Nhật ký quyết định kỹ thuật (ADR)

> Mỗi quyết định: bối cảnh → quyết định → lý do → hệ quả. Trạng thái: `Accepted` / `Proposed` / `Superseded by ADR-xxx`. AI agent được thêm ADR mới với trạng thái `Proposed`; chỉ người dùng chuyển sang `Accepted`.

---

## ADR-001 · Dùng Gemini qua SDK `google-genai` (Interactions API) — Accepted
- **Bối cảnh**: JD mục tiêu làm việc với Gemini trên GCP. SDK cũ `google-generativeai` đã deprecated.
- **Quyết định**: Chỉ dùng `google-genai` >= 3.5. Model name đọc từ env. Mọi lời gọi đi qua interface `LLMClient`/`Embedder`.
- **Hệ quả**: Đổi provider chỉ cần viết thêm 1 implementation; unit test không phụ thuộc mạng.

## ADR-002 · ChromaDB cho vector store baseline — Accepted
- **Lý do**: chạy local, không cần Docker, có metadata filter (`expert_id`, `year`), đủ cho vài nghìn chunk.
- **Hệ quả**: Nếu cần scale hoặc hybrid native thì cân nhắc Qdrant (ADR mới).

## ADR-003 · LightRAG là thử nghiệm, không phải mặc định — Accepted
- **Bối cảnh**: Graph RAG hứa hẹn hiểu liên kết khái niệm tốt hơn, nhưng index tốn nhiều token và chậm.
- **Quyết định**: Implement như một `KnowledgeStore` thay thế được; chỉ thành mặc định nếu eval chứng minh tốt hơn với chi phí chấp nhận được (T14).

## ADR-004 · Eval harness tự viết + Gemini judge thay vì dùng nguyên RAGAS/DeepEval — Accepted
- **Lý do**: kiểm soát hoàn toàn định nghĩa metric, prompt judge minh bạch và version hoá, dễ giải thích khi phỏng vấn, không phụ thuộc OpenAI mặc định của các thư viện.
- **Hệ quả**: Tự viết nhiều code hơn. Judge phải được hiệu chỉnh bằng nhãn người (EVAL_SPEC mục 4). Có thể dùng RAGAS song song để đối chiếu (tuỳ chọn).

## ADR-005 · Không commit dữ liệu gốc — Accepted
- **Lý do**: bản quyền thuộc tác giả. Repo chỉ chứa script tải, manifest mẫu, fixture nhỏ tự viết cho test.

## ADR-006 · Chunk theo ký tự (không theo token) ở baseline — Accepted
- **Lý do**: xác định, không phụ thuộc tokenizer, test dễ. Kích thước tối ưu sẽ được chọn bằng eval.

## ADR-007 · Từ chối dựa trên ngưỡng retrieval trước khi gọi LLM — Accepted
- **Lý do**: chống bịa ở tầng hệ thống thay vì chỉ dựa vào prompt; tiết kiệm token với câu ngoài phạm vi.
- **Hệ quả**: Ngưỡng `min_score` phải được tune trên dev set riêng (không phải golden set) để tránh overfit.

## ADR-008 · Tiếng Anh cho dữ liệu, prompt, câu hỏi eval; tài liệu nội bộ tiếng Việt — Accepted
- **Lý do**: dữ liệu gốc tiếng Anh; README tiếng Anh cho nhà tuyển dụng; tài liệu điều phối viết tiếng Việt cho chủ dự án.

<!-- Thêm ADR mới bên dưới -->

## ADR-009 · Kết luận thử nghiệm LightRAG (V3-graph, T14) — Proposed
- **Bối cảnh**: Cần đánh giá bằng số liệu thực nghiệm xem Graph RAG (`lightrag-hku==1.4.9.7`) có xứng đáng thay thế `HybridStore` (Chroma + BM25) làm mặc định hay không (theo ADR-003).
- **Thực nghiệm có kiểm soát** (`eval/reports/20261209_t14_lightrag_subset_bench.json`, trên 1 tài liệu trọn vẹn `ch_2024_sampling` = 23 chunks, `gemini-3.5-flash-lite` + `gemini-embedding-2`, `entity_extract_max_gleaning=0`):
  - **Index time**: `LightRAG` **195.74s** vs `HybridStore` **3.08s** (**63.6x chậm hơn**).
  - **Chi phí index**: `LightRAG` tốn **27 LLM calls / 87,434 tokens (~3,801 tokens/chunk)** + **231 embeddings (~10.0x)**; `HybridStore` tốn **0 LLM tokens** + **23 embeddings**. Ngoại suy toàn bộ 3,914 chunks: LightRAG tốn **~14.9 triệu LLM tokens** và **~39,300 embeddings**.
  - **Chất lượng & chi phí query** (4 câu `ch-t-01`, `ch-o-01/02/03`): cả 2 đều đạt `hit@5=1.0`, `correctness=1.0`, `faithfulness=1.0`, `trap_refusal=1.0`; nhưng `LightRAG` tiêu tốn **2,391 tokens/query** (gấp **3.8x** so với `631.8` của `HybridStore` do không có absolute cosine score để retrieval guardrail chặn sớm ở 0 token, cộng thêm 1 LLM call trích keyword trong mỗi lần `query_data`).
- **Quyết định**: **KHÔNG chọn `LightRAGStore` làm mặc định**. Giữ `HybridStore` làm backend mặc định; giữ `LightRAGStore` như một optional `KnowledgeStore` (`uv sync --extra graph`) với lazy import, cô lập thư mục theo `expert_id` và `chunks_meta.jsonl`.
- **Hệ quả**: Tiết kiệm ~14.9M token index và giữ độ trễ thấp, đồng thời vẫn chứng minh kiến trúc `KnowledgeStore` thay thế linh hoạt được Graph RAG mà không đổi code pipeline.
