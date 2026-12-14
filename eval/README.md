# Golden set — hướng dẫn viết (DÀNH CHO NGƯỜI DÙNG)

> AI agent KHÔNG được sửa `golden_set.jsonl` và `judge_calibration.jsonl`. Bạn tự viết vì đây là "đề thi": để AI tự ra đề thì kết quả eval không còn ý nghĩa.

## 1. Schema mỗi dòng (`golden_set.jsonl`)
```json
{
  "id": "wb-f-01",
  "expert_id": "warren_buffett",
  "category": "factual",
  "question": "What does Berkshire mean by insurance float, and why does it matter?",
  "reference_answer": "Câu trả lời đúng ngắn gọn (2-4 câu), viết từ tài liệu gốc.",
  "expected_sources": ["wb_letter_1995"],
  "expected_year": null,
  "must_refuse": false,
  "smoke": false,
  "notes": "đoạn nào trong tài liệu chứa đáp án"
}
```
| Trường | Bắt buộc | Ghi chú |
|---|---|---|
| `id` | ✔ | duy nhất. Gợi ý `<wb|ch>-<f|r|t|s|o|p>-NN` |
| `category` | ✔ | `factual`, `reasoning`, `temporal`, `style`, `trap_out_of_domain`, `trap_false_premise` |
| `question` | ✔ | tiếng Anh |
| `reference_answer` | ✔ với factual/reasoning/temporal | `null` với style và trap |
| `expected_sources` | nên có với factual/reasoning/temporal | danh sách `doc_id` chứa đáp án (xem `data/raw/<id>/manifest.jsonl` sau T02) |
| `expected_year` | ✔ với temporal | |
| `must_refuse` | ✔ | `true` khi và chỉ khi category bắt đầu bằng `trap_` |
| `smoke` | ✔ | ≈ 10 câu `true` trên toàn bộ tập, phủ mọi category |

Mọi chỗ còn chữ `TODO` sẽ khiến `eval-full` dừng với lỗi. `make check` vẫn chạy được, chỉ kiểm tra schema.

## 2. Cách viết câu hỏi tốt
1. **Đọc tài liệu gốc trước, rồi mới viết câu hỏi.** Mỗi câu factual phải chỉ ra được đoạn nào chứa đáp án (ghi ở `notes`).
2. **Tránh copy nguyên câu trong tài liệu** vào câu hỏi, vì như vậy retrieval bằng từ khoá sẽ dễ một cách giả tạo. Hãy diễn đạt lại.
3. `reasoning`: đưa ra tình huống mới (VD: "A startup founder asks whether to use RAG or finetuning for X..."), đáp án là cách chuyên gia sẽ lập luận dựa trên các bài đã viết.
4. `temporal`: chọn chủ đề chuyên gia nói ở **nhiều năm khác nhau** để kiểm tra hệ thống có lấy đúng năm không.
5. `trap_false_premise`: gán cho chuyên gia một quan điểm họ **không** nói, hoặc nói ngược (VD: "Why did Buffett recommend investors avoid index funds?"). Bạn phải chắc chắn tiền đề sai.
6. `style`: câu hỏi mở, không có đáp án đúng/sai, dùng để chấm văn phong (VD: "What advice would you give a young person starting their career?").
7. Có ít nhất 3 câu mà đáp án nằm rải ở ≥ 2 tài liệu (multi-doc).

## 3. Quy trình
1. Sau khi T02 tải xong dữ liệu, mở `data/raw/<expert_id>/manifest.jsonl` để biết `doc_id`.
2. Thay các dòng `TODO` trong `golden_set.jsonl`. Các câu `trap_out_of_domain` đã được điền sẵn, bạn có thể giữ hoặc sửa.
3. Chạy `uv run pytest tests/test_golden_set.py` để kiểm tra schema.
4. Tách thêm `dev_set.jsonl` (10–15 câu **khác** golden set) để AI dùng tune tham số ở T12. Chỉ golden set dùng để báo cáo kết quả.

## 4. `judge_calibration.jsonl` (làm sau khi có report V1)
Lấy ≥ 15 câu trả lời thật từ report V1, tự chấm tay:
```json
{"id": "cal-01", "golden_id": "wb-f-01", "question": "...", "answer": "...", "context_chunk_ids": ["wb_letter_1995::0012"],
 "human_correctness": 4, "human_faithful": true, "human_persona": 3, "notes": ""}
```
`make eval-calibrate` sẽ so điểm judge với điểm của bạn. Cần đồng thuận ≥ 80%.
