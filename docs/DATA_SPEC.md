# DATA_SPEC — Dữ liệu

> Nguyên tắc: **100% dữ liệu thật, công khai, truy được nguồn.** Không dùng LLM sinh dữ liệu thay cho dữ liệu chuyên gia. Dữ liệu gốc không được commit lên repo (bản quyền thuộc tác giả). Repo chỉ chứa script tải + manifest mẫu.

## 1. Nguồn dữ liệu

### 1.1 `chip_huyen` — Blog kỹ thuật ML/AI
| Thuộc tính | Giá trị |
|---|---|
| Nguồn | Blog https://huyenchip.com/blog/ (HTML) + tài liệu Markdown kỹ thuật công khai từ các repo GitHub chính thức của Chip Huyen (`chiphuyen/aie-book`, `chiphuyen/dmls-book`, `chiphuyen/machine-learning-systems-design`, `chiphuyen/ml-interviews-book`) |
| Định dạng | HTML (blog) + Markdown (book summaries, ML systems design booklet & ML interviews chapters) |
| Phạm vi | Các bài **tiếng Anh, chủ đề kỹ thuật & nghề nghiệp ML/AI** (ML systems, MLOps, LLM, RAG, agents, evaluation, data, ML interviews...). Bỏ bài tiếng Việt, thông báo ngắn, bài thuần cá nhân |
| Ước lượng | ~100–120 bài (~1,200–1,500 chunks) |
| Thách thức | Code block, bảng, ảnh, footnote, link nội bộ, chủ đề trải dài nhiều năm (quan điểm có thể thay đổi theo thời gian) |

### 1.2 `warren_buffett` — Thư gửi cổ đông Berkshire Hathaway
| Thuộc tính | Giá trị |
|---|---|
| Nguồn | https://www.berkshirehathaway.com/letters/letters.html + Owner's Manual (`ownman.pdf`) + bản ghi Q&A sinh viên & phỏng vấn CNBC công khai (`user-4401/warren-buffett-archive`) |
| Định dạng | **HTML** (thư cũ), **PDF** (thư mới + Owner's Manual), và **Markdown** (Q&A & phỏng vấn đối thoại) |
| Phạm vi | Thư thường niên 1977–2024 + Owner's Manual + 14 buổi Q&A/phỏng vấn chọn lọc |
| Ước lượng | ~60–65 tài liệu (~3,400–3,600 chunks) |
| Thách thức | PDF có header/footer lặp lại, gạch nối cuối dòng, bảng số liệu, footnote; nhiều năm nói về cùng chủ đề (dễ nhầm năm) |

> Nếu nguồn nào không tải được (đổi cấu trúc, chặn bot...), AI phải **dừng và báo người dùng**, không tự thay bằng nguồn khác hoặc dữ liệu tự sinh. Tôn trọng `robots.txt`, delay ≥ 1s giữa các request.

## 2. Bố cục lưu trữ
```
data/raw/<expert_id>/
├── manifest.jsonl          # 1 dòng / tài liệu (schema bên dưới)
└── files/<doc_id>.<md|html|pdf>
data/processed/<expert_id>/
├── documents.jsonl         # Document đã parse + chuẩn hoá (chỉ tài liệu valid)
└── chunks.jsonl            # Chunk
data/reports/validation_<expert_id>.md
```

### 2.1 Schema `manifest.jsonl`
```json
{"doc_id": "wb_letter_2008", "expert_id": "warren_buffett", "title": "Berkshire Hathaway Shareholder Letter 2008",
 "source_url": "https://www.berkshirehathaway.com/letters/2008ltr.pdf", "local_path": "files/wb_letter_2008.pdf",
 "format": "pdf", "published_date": null, "year": 2008, "downloaded_at": "2026-12-08T10:00:00Z", "sha256": "..."}
```
*(URL trong ví dụ chỉ để minh hoạ cấu trúc; URL thật lấy từ trang index.)*

### 2.2 Quy ước `doc_id`
- `warren_buffett`: `wb_letter_<year>` (VD `wb_letter_1987`)
- `chip_huyen`: `ch_<yyyy>_<slug>` (VD `ch_2023_building-llm-applications`), slug lấy từ tên file, chỉ gồm `[a-z0-9-]`
- Chung: `^[a-z0-9_\-]+$`, duy nhất toàn hệ thống.

### 2.3 Metadata `year`
- `warren_buffett`: `year` = **năm tài chính mà thư tổng kết** (thư viết đầu năm 2009 về năm 2008 → `year = 2008`). Ghi rõ quy ước này vào README.
- `chip_huyen`: `year` = năm của `published_date` trong front matter / tên file.

## 3. Chuẩn hoá (trước khi validate)
1. Unicode NFKC; chuẩn hoá xuống dòng `\n`; gộp khoảng trắng thừa.
2. HTML: bỏ script/style/nav; giữ đoạn văn và heading.
3. PDF: bỏ header/footer lặp lại trên ≥ 50% số trang; nối từ bị gạch nối cuối dòng (`busi-\nness` → `business`); bỏ số trang đứng riêng.
4. Markdown: bỏ front matter khỏi `text` (nhưng dùng để lấy metadata); giữ heading `#`; thay ảnh bằng alt text; giữ code block nhưng đánh dấu được.
5. Không sửa nội dung câu chữ của tác giả.

## 4. Luật validate (`validate_documents`)
| Code | Điều kiện | Severity | Xử lý |
|---|---|---|---|
| `EMPTY_TEXT` | `text.strip()` rỗng | error | loại |
| `TOO_SHORT` | `len(text.strip()) < min_chars` (mặc định 200) | error | loại |
| `DUPLICATE_ID` | `doc_id` xuất hiện > 1 lần | error | giữ bản đầu tiên, loại các bản sau |
| `DUPLICATE_TEXT` | hash nội dung (sau khi chuẩn hoá khoảng trắng + lowercase) trùng tài liệu trước đó | error | loại bản sau |
| `EXPERT_MISMATCH` | `doc.expert_id != expert_id` đang ingest | error | loại |
| `MISSING_METADATA` | `year is None` hoặc `source_url` rỗng hoặc `title` rỗng | warning | giữ, ghi report |
| `ENCODING_ARTIFACT` | chứa `\ufffd` hoặc mojibake phổ biến (`Ã©`, `â€™`, `â€œ`, `Ã¢`) | warning | giữ, ghi report |

- Mỗi tài liệu có thể có nhiều issue. `ValidationReport.valid` = tài liệu không có issue mức `error`.
- `to_markdown()` xuất: tổng số tài liệu, số valid, bảng đếm theo code, danh sách issue (doc_id, code, message).
- Report được ghi ra `data/reports/validation_<expert_id>.md` mỗi lần `ingest`.

## 5. Chunking
- Baseline: tách theo đoạn văn (`\n\n`), gom đến `max_chars` (1500), overlap `overlap_chars` (200). Đoạn nào dài hơn `max_chars` thì tách tiếp theo câu.
- Markdown: `section` = heading gần nhất phía trên chunk.
- Mỗi chunk kế thừa `doc_id, expert_id, title, source_url, year`.
- `chunk_id = f"{doc_id}::{index:04d}"`, chạy lại cùng input phải ra cùng kết quả.
- Không chunk nào rỗng; không chunk nào dài hơn `max_chars`.
- Thử nghiệm chunk size khác (800 / 1500 / 2500) được ghi vào `DECISIONS.md` kèm số liệu eval.

## 6. Thống kê bắt buộc sau ingest (in ra + ghi report)
Số tài liệu (raw / valid), số chunk, độ dài chunk (min / median / max), phân bố theo năm, top issue codes.
