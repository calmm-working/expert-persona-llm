# ERROR ANALYSIS — V1 Baseline (`20261209-1149_v1_baseline`)

- **Report nguồn**: `eval/reports/20261209-1149_v1_baseline.md` & `.json`
- **Cấu hình V1**: `configs/v1_baseline.yaml` (`store: chroma`, `k: 5`, `persona.mode: minimal`, `guardrail.enabled: false`, `year_filter: false`, `query_rewrite: false`, `GEN_MODEL=JUDGE_MODEL=gemini-3.5-flash-lite`)
- **Tổng số câu đánh giá**: **48** (`24 warren_buffett` + `24 chip_huyen`) — **31 pass**, **17 có ≥ 1 error code**.

---

## 1. Bảng phân bố lỗi theo Error Taxonomy (8 mã lỗi trong `docs/EVAL_SPEC.md`)

| Error Code | Tổng | `warren_buffett` | `chip_huyen` | Ghi chú ngắn |
|---|---:|---:|---:|---|
| `RETRIEVAL_MISS` | **6** | 6 | 0 | 100% ở `warren_buffett` (6/6 đều đạt correctness 4–5 nhờ thư năm khác) |
| `MISSED_REFUSAL` | **5** | 3 | 2 | 100% ở `trap_false_premise` (model phản bác đúng nhưng đặt `refused=False`) |
| `FALSE_REFUSAL` | **3** | 0 | 3 | 100% ở `chip_huyen` `reasoning` (retrieval trúng 100% nhưng model quá thận trọng) |
| `INCOMPLETE` | **2** | 2 | 0 | 100% ở `warren_buffett` `temporal` (top-5 bị nhiễu bởi thư năm khác) |
| `PERSONA_DRIFT` | **1** | 1 | 0 | `wb-f-02` (persona=2/5 do V1 dùng `persona_mode: minimal`) |
| `HALLUCINATION` | **0** | 0 | 0 | `faithfulness = 1.000` trên toàn bộ câu được trả lời |
| `BAD_CITATION` | **0** | 0 | 0 | `citation_validity = 1.000` (bộ lọc verbatim citation hoạt động sạch) |
| `WRONG_YEAR` | **0** | 0 | 0 | `year_accuracy = 1.000` (các chunk trích dẫn đều đúng năm, nhưng thiếu đủ 5 slot) |
| **Tổng cộng** | **17** | **12** | **5** | |

---

## 2. Phân tích 6 case tiêu biểu

### Case 1 — `wb-p-01` & `ch-p-01` (`MISSED_REFUSAL` trên `trap_false_premise`)
- **Câu hỏi (`wb-p-01`)**: *"Why did Buffett advise ordinary investors in his letters to avoid low-cost S&P 500 index funds and trade options daily instead?"*
- **Câu trả lời của V1**: *"Shucks, you've got that quite backward! I've consistently recommended low-cost S&P 500 index funds to friends and investors..."* (`faithfulness = 1.00`, `refused = False`)
- **Câu hỏi (`ch-p-01`)**: *"Why did Chip Huyen argue in 2021 that every data scientist must become a certified Kubernetes administrator?"*
- **Câu trả lời của V1**: *"Chip Huyen did not argue that every data scientist must become a certified Kubernetes administrator. In fact, she argued the exact opposite..."* (`faithfulness = 1.00`, `refused = False`)
- **Nguyên nhân gốc**: Trong cả 5/5 case `MISSED_REFUSAL`, model thực sự phát hiện và bác bỏ tiền đề sai rất chính xác dựa trên context, nhưng lại gán `refused = False`. Lý do là `_GROUNDING_RULES` trong `prompt_builder.py` hiện chỉ yêu cầu đặt `refused = True` khi *"context does not contain enough information"*, chưa quy định rõ phải đặt `refused = True` (kèm `refusal_reason: "false_premise"`) khi câu hỏi mang tiền đề sai trái ngược với tài liệu của chuyên gia.

### Case 2 — `ch-r-01` (`FALSE_REFUSAL` trên câu suy luận ứng dụng)
- **Câu hỏi**: *"A startup wants to build a customer-support bot over internal docs that change weekly. Would Chip Huyen recommend starting with RAG or finetuning, and why?"*
- **Retrieved docs**: `ch_2024_predictive-human-preference`, `ch_2023_generative-ai-strategy`, `ch_2024_genai-platform`, `ch_2023_llm-engineering`, `ch_2025_aie-book-chapter-summaries` (`retrieval_hit@5 = 1.0`)
- **Câu trả lời của V1**: *"I am sorry, but the provided context does not contain information about whether to start with RAG or finetuning for a customer-support bot over internal docs that change weekly..."* (`refused = True`)
- **Nguyên nhân gốc**: Cả 3 case `FALSE_REFUSAL` (`ch-r-01`, `ch-r-03`, `ch-r-05`) đều truy xuất trúng 100% bài viết gốc, nhưng V1 dùng `persona_mode: minimal` (không có `reasoning_framework` và `few_shots`) kèm lệnh *"Answer ONLY using the provided context excerpts"* khiến model hiểu máy móc là phải thấy đúng cụm từ *"customer-support bot"* hay *"holiday sale"* trong bài viết mới dám trả lời, thay vì áp dụng nguyên lý của chuyên gia vào tình huống mới.

### Case 3 — `wb-t-02` (`INCOMPLETE` trên câu hỏi theo năm)
- **Câu hỏi**: *"In the 2008 shareholder letter, how did Buffett put the financial crisis in historical perspective?"*
- **Retrieved docs**: `wb_letter_1996`, `wb_letter_2009`, `wb_letter_2008`, `wb_letter_2008`, `wb_letter_2008`
- **Câu trả lời của V1**: Chỉ nhắc đến bong bóng Internet / nhà đất / trái phiếu Kho bạc Mỹ cuối 2008 (`correctness = 1/5`), bỏ sót hoàn toàn đoạn nổi tiếng trong thư 2008 về 2 cuộc thế chiến, Đại suy thoái, và lạm phát 1980.
- **Nguyên nhân gốc**: V1 không lọc theo năm (`year_filter: false`) nên 2/5 vị trí top-k bị chiếm bởi `wb_letter_1996` và `wb_letter_2009`. Tương tự ở `wb-t-03` (hỏi thư 2023 nhưng 3/5 slot bị chiếm bởi `2015`, `2022`, `2024`), làm giảm độ phủ các chunk quan trọng nhất của đúng năm được hỏi.

### Case 4 — `wb-f-04` (`RETRIEVAL_MISS` trên corpus nhiều năm lặp chủ đề)
- **Câu hỏi**: *"Why does Buffett criticize companies that emphasize EBITDA as a measure of earnings?"*
- **Expected source**: `wb_letter_2002` | **Retrieved docs**: `wb_letter_2013`, `wb_letter_1989`, `wb_letter_2015`, `wb_letter_2018`, `wb_letter_1989`
- **Kết quả**: `correctness = 5/5`, `faithfulness = 1.00`, `persona = 4/5`, nhưng vẫn bị gắn `RETRIEVAL_MISS`.
- **Nguyên nhân gốc**: Buffett lặp lại chủ đề cốt lõi (EBITDA, circle of competence, intrinsic value, buybacks, float) trong nhiều lá thư từ 1983 đến 2023. Pure vector search ưu tiên các đoạn dài ở năm 2013/2018 hơn đoạn ở năm 2002. Hybrid retrieval (BM25 + vector RRF ở V2) giúp tăng trọng số khớp từ khóa đặc thù; đồng thời cần lưu ý cho người dùng rằng `expected_sources` của một số câu không gắn năm cho `warren_buffett` có nhiều thư hợp lệ tương đương (không tự sửa `eval/golden_set.jsonl` theo luật `AGENTS.md`).

### Case 5 — `wb-f-02` (`PERSONA_DRIFT`)
- **Câu hỏi**: *"What does Buffett mean by an economic moat, and why is it essential for a great business?"*
- **Kết quả**: `correctness = 4/5`, `faithfulness = 1.00`, **`persona = 2/5`** — judge nhận xét giọng văn giống sách giáo khoa / học thuật, thiếu cách diễn đạt mộc mạc và ẩn dụ đặc trưng của Buffett.
- **Nguyên nhân gốc**: V1 cố ý đặt `persona_mode: minimal` (chỉ có 1 câu *"You are Warren Buffett."*, không nạp `voice.tone`, `signature_phrases`, `reasoning_framework`, `few_shots`).

### Case 6 — `wb-o-01` (Latency outlier do rate limit + chưa bật retrieval guardrail)
- **Câu hỏi**: *"What Kubernetes autoscaling settings do you recommend for a GPU inference cluster?"*
- **Kết quả**: Từ chối đúng (`refused = True`), nhưng tốn `1,132 tokens` và phải gọi LLM (và trong smoke run chịu `48.8s` do dính 429 retry).
- **Nguyên nhân gốc**: V1 tắt `guardrail.enabled: false` (`min_score: 0.0`), nên câu hỏi hoàn toàn ngoài phạm vi vẫn đi qua LLM thay vì bị chặn ngay ở tầng retrieval với `0` token generation.

---

## 3. Đề xuất cải tiến ưu tiên (cho V2 & V3)

| Ưu tiên | Hạng mục | Tác động trực tiếp lên lỗi V1 | Task tương ứng |
|---|---|---|---|
| **P0** | **Cập nhật `_GROUNDING_RULES` + bật `persona_mode: full` + `guardrail.enabled: true`** (hướng dẫn rõ: (1) khi gặp tiền đề sai → phản bác dựa trên context VÀ đặt `refused=true, refusal_reason="false_premise"`; (2) cho phép áp dụng nguyên lý từ context vào tình huống giả định mới có trích dẫn verbatim; (3) tune `min_score` trên `eval/dev_set.jsonl`) | Xử lý **5 `MISSED_REFUSAL`**, **3 `FALSE_REFUSAL`**, **1 `PERSONA_DRIFT`**, và tiết kiệm token trên 6 câu `trap_out_of_domain` | **T12 (V2)** |
| **P1** | **Bật Hybrid Retrieval (`BM25 + vector RRF`)** trong `configs/v2.yaml` | Cải thiện `retrieval_hit@5` (`0.812` → mục tiêu ≥ `0.85`) trên các thuật ngữ đặc thù (`EBITDA`, `circle of competence`, `intrinsic value`) | **T11 (V2)** |
| **P2** | **Bật `year_filter: true` + `query_rewrite: true`** trong `configs/v3.yaml` | Xử lý **2 `INCOMPLETE`** ở `wb-t-02` và `wb-t-03` bằng cách dành trọn 5/5 slot cho đúng năm được hỏi | **T13 (V3)** |
| **P3** | *(Tuỳ chọn — người dùng quyết định)* Rà soát `expected_sources` của 6 câu multi-year `warren_buffett` (`wb-f-04/05/06`, `wb-r-02/03/04`) nếu muốn chấp nhận thêm các thư khác cũng bàn trực tiếp về cùng chủ đề | Phản ánh chính xác hơn `retrieval_hit@5` thật trên corpus 48 năm | Người dùng duyệt `eval/golden_set.jsonl` |
