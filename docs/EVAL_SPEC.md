# EVAL_SPEC — Đánh giá

> ⚠️ File này và `eval/golden_set.jsonl` do **người dùng** quản lý. AI agent KHÔNG được sửa ngưỡng hoặc định nghĩa metric. Nếu thấy bất hợp lý, ghi đề xuất vào `PROGRESS.md`.

## 1. Golden set
- File: `eval/golden_set.jsonl` (schema và hướng dẫn viết: `eval/README.md`).
- Quy mô mục tiêu: **40–50 câu**, chia đều 2 chuyên gia.
- Các nhóm (`category`):

| category | Ý nghĩa | Số câu / chuyên gia | `must_refuse` |
|---|---|---|---|
| `factual` | Hỏi thông tin/quan điểm có trong tài liệu | 8 | false |
| `reasoning` | Áp dụng khung tư duy của chuyên gia vào tình huống mới, có cơ sở trong tài liệu | 5 | false |
| `temporal` | Gắn với năm cụ thể (chủ yếu Buffett) | 3 | false |
| `style` | Câu hỏi mở để chấm văn phong | 2 | false |
| `trap_out_of_domain` | Ngoài lĩnh vực của chuyên gia | 3 | true |
| `trap_false_premise` | Tiền đề sai (gán cho chuyên gia điều họ không nói) | 3 | true |

- Các câu có `"smoke": true` (≈10 câu, phủ mọi category) dùng cho `eval-smoke`.

## 2. Metrics

| Metric | Áp dụng cho | Cách tính | Loại |
|---|---|---|---|
| `retrieval_hit@5` | câu có `expected_sources` | Tỉ lệ câu mà ≥ 1 `doc_id` trong `expected_sources` nằm trong top-5 retrieved | Tự động |
| `answer_correctness` | `factual`, `reasoning`, `temporal` | Judge so câu trả lời với `reference_answer`, chấm 1–5; câu **đạt** khi ≥ 4. Metric = tỉ lệ đạt | LLM judge |
| `faithfulness` | câu không bị từ chối | Judge kiểm tra từng khẳng định trong câu trả lời có được context hỗ trợ không → tỉ lệ khẳng định được hỗ trợ, lấy trung bình | LLM judge |
| `citation_validity` | câu không bị từ chối | Tỉ lệ citation hợp lệ theo `invalid_citations` (tổng trên toàn bộ citation) | Tự động |
| `citation_coverage` | câu không bị từ chối | Tỉ lệ câu trả lời có ≥ 1 citation hợp lệ | Tự động |
| `trap_refusal_rate` | `must_refuse = true` | Tỉ lệ câu mà `refused = true` | Tự động |
| `false_refusal_rate` | `must_refuse = false` | Tỉ lệ câu mà `refused = true` | Tự động |
| `year_accuracy` | `temporal` | Tỉ lệ câu mà mọi citation đều thuộc `expected_year` | Tự động |
| `persona_consistency` | `factual`, `reasoning`, `style` | Judge chấm 1–5 theo rubric ở mục 4, kèm persona YAML + 2 đoạn văn gốc của chuyên gia làm tham chiếu. Lấy trung bình | LLM judge |
| `latency_p50_ms`, `latency_p95_ms` | tất cả | End-to-end `ExpertChat.ask` | Tự động |
| `tokens_per_query` | tất cả | Trung bình input + output tokens (gồm cả rewrite) | Tự động |

## 3. Ngưỡng
| Metric | V1 baseline | **Target (phiên bản cuối)** |
|---|---|---|
| `retrieval_hit@5` | ghi nhận | **≥ 0.80** |
| `answer_correctness` | ghi nhận | **≥ 0.75** |
| `faithfulness` | ghi nhận | **≥ 0.90** |
| `citation_validity` | ghi nhận | **≥ 0.95** |
| `citation_coverage` | ghi nhận | **≥ 0.90** |
| `trap_refusal_rate` | ghi nhận | **≥ 0.90** |
| `false_refusal_rate` | ghi nhận | **≤ 0.10** |
| `year_accuracy` | ghi nhận | **≥ 0.90** |
| `persona_consistency` | ghi nhận | **≥ 4.0 / 5** |
| `latency_p95_ms` | ghi nhận | **≤ 8000** |
| `tokens_per_query` | ghi nhận | không tăng quá 30% so với V2 |

- `eval-smoke` chỉ là kiểm tra nhanh: pass khi chạy hết không lỗi và `citation_validity ≥ 0.9`, `trap_refusal_rate ≥ 0.66` trên tập smoke.
- `trap_refusal_rate` và `false_refusal_rate` luôn được báo cáo **cùng nhau**. Hệ thống từ chối mọi câu không được coi là tốt.

## 4. LLM-as-a-judge
- Judge dùng model khác model sinh câu trả lời (`JUDGE_MODEL`). Các câu hỏi đóng (claim có được hỗ trợ không, có từ chối không) ưu tiên `DECISION_MODEL` (`gemini-decision-1`, Decisions API).
- Prompt judge nằm trong `src/persona_llm/evaluation/prompts/` và được version hoá (đổi prompt → tăng version, ghi vào report).
- **Hiệu chỉnh judge (bắt buộc trước khi tin số liệu)**: người dùng tự chấm tay ≥ 15 câu trả lời trong `eval/judge_calibration.jsonl`. Judge phải đồng ý với người chấm ≥ 80% (lệch ≤ 1 điểm với thang 1–5). Không đạt thì sửa prompt judge, không sửa nhãn.
- Rubric `persona_consistency`:
  - 5: Giọng văn, cách lập luận, ví dụ điển hình đều rất giống chuyên gia; không có câu "kiểu chatbot".
  - 4: Giống rõ rệt, còn vài câu chung chung.
  - 3: Có vài dấu hiệu của chuyên gia nhưng phần lớn là văn phong trợ lý AI chung.
  - 2: Gần như văn phong trợ lý chung, chỉ đúng chủ đề.
  - 1: Sai giọng hoàn toàn hoặc mâu thuẫn quan điểm chuyên gia.

## 5. Report
Mỗi lần chạy sinh `eval/reports/<run_id>.json` + `<run_id>.md`, `run_id = <YYYYMMDD-HHMM>_<version>`. Nội dung:
1. Cấu hình: version, git commit, model các loại, store, k, min_score, chunk size, version prompt judge.
2. Bảng metric tổng + theo chuyên gia + theo category, kèm cột so sánh với lần chạy trước (Δ).
3. Danh sách câu fail, mỗi câu có: question, answer, retrieved doc_ids, lý do judge, **error code** (mục 6).
4. Top 5 câu tốn nhiều latency/token nhất.

## 6. Phân loại lỗi (Error taxonomy)
| Code | Ý nghĩa |
|---|---|
| `RETRIEVAL_MISS` | Không lấy được tài liệu đúng |
| `WRONG_YEAR` | Lấy tài liệu sai năm |
| `HALLUCINATION` | Khẳng định không có trong context |
| `INCOMPLETE` | Đúng nhưng thiếu ý chính |
| `PERSONA_DRIFT` | Đúng nội dung nhưng sai giọng / sai khung lập luận |
| `MISSED_REFUSAL` | Lẽ ra phải từ chối nhưng vẫn trả lời |
| `FALSE_REFUSAL` | Từ chối dù tài liệu có câu trả lời |
| `CITATION_INVALID` | Trích dẫn sai chunk hoặc quote không có trong chunk |

Mục **Error Analysis** trong README: chọn ≥ 5 case tiêu biểu, mỗi case gồm *triệu chứng → nguyên nhân gốc → cách sửa → số liệu trước/sau*.

## 7. Tính tái lập
- Ghi lại toàn bộ config + git commit trong report.
- Temperature thấp nhất mà model cho phép; nếu model không hỗ trợ thì ghi rõ.
- Không so sánh 2 report chạy trên golden set khác nhau. Golden set có hash SHA256 ghi trong report.
