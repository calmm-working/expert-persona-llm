# PRD — Expert Persona LLM

## 1. Bối cảnh
Hiện có nhiều nhu cầu tạo "bản sao AI" của một chuyên gia: trả lời câu hỏi bằng **chính tri thức** của người đó, **lập luận theo cách** người đó hay lập luận, và **diễn đạt bằng văn phong** của họ. Đồng thời AI phải **không bịa** những điều chuyên gia chưa từng nói.

Hai vấn đề hay gặp ở các chatbot "đóng vai":
1. **Hallucination**: bịa quan điểm, số liệu, trích dẫn.
2. **Không tái sử dụng được**: mỗi chuyên gia lại viết một hệ thống riêng.

## 2. Mục tiêu
| # | Mục tiêu | Đo bằng |
|---|---|---|
| G1 | Trả lời đúng tri thức của chuyên gia, có trích dẫn nguồn kiểm chứng được | `answer_correctness`, `citation_validity`, `retrieval_hit@k` |
| G2 | Không bịa: từ chối khi tài liệu không đề cập hoặc câu hỏi có tiền đề sai | `faithfulness`, `trap_refusal_rate`, `false_refusal_rate` |
| G3 | Giữ đúng văn phong và khung lập luận của chuyên gia | `persona_consistency` (rubric 1–5) |
| G4 | Framework tổng quát: thêm chuyên gia mới không phải sửa code | Thêm chuyên gia thứ 2 chỉ bằng YAML + data; có test chứng minh |
| G5 | Mọi cải tiến đều được chứng minh bằng số liệu | Bảng benchmark V1 → V2 → V3 + Error Analysis trong README |

## 3. Người dùng & use case
- **Người dùng cuối**: hỏi đáp với chuyên gia ảo qua UI web, xem được nguồn trích dẫn.
- **Kỹ sư vận hành**: thêm chuyên gia mới, chạy validate dữ liệu, chạy eval để so sánh các phiên bản.

Use case chính:
1. UC1 — Chọn chuyên gia → đặt câu hỏi → nhận câu trả lời theo văn phong chuyên gia + danh sách trích dẫn (tài liệu, năm, đoạn trích).
2. UC2 — Hỏi ngoài phạm vi / tiền đề sai → chuyên gia ảo từ chối lịch sự theo đúng giọng, nói rõ lý do.
3. UC3 — Hỏi về một năm cụ thể (VD: "Năm 2008 ông nghĩ gì về phái sinh?") → chỉ dùng tài liệu đúng năm đó.
4. UC4 — Kỹ sư thêm chuyên gia: tạo `experts/<id>.yaml` + `data/raw/<id>/` → `ingest` → `index` → dùng được ngay.
5. UC5 — Kỹ sư chạy `eval-full` → nhận report so sánh với lần chạy trước.

## 4. Phạm vi (In scope)
- Pipeline dữ liệu: load (Markdown/HTML/PDF) → validate → chuẩn hoá metadata → chunk.
- Knowledge store có thể thay thế: Vector (Chroma), Hybrid (BM25 + Vector), Graph (LightRAG, dạng thử nghiệm).
- Persona config dạng YAML: văn phong, khung lập luận, quy tắc trả lời, few-shot, câu từ chối.
- Sinh câu trả lời có cấu trúc (Pydantic): answer + citations + refused + usage.
- Guardrail chống bịa: ngưỡng điểm retrieval, kiểm tra citation, xử lý câu hỏi ngoài phạm vi.
- Eval harness: golden set, metric tự động, LLM-as-a-judge đã hiệu chỉnh, report Markdown/JSON.
- FastAPI (streaming SSE) + Streamlit UI hiển thị citation, latency, token.
- Unit test, CI (GitHub Actions), Dockerfile.

## 5. NON-GOALS (KHÔNG làm, kể cả khi "tiện tay")
- ❌ Fine-tuning / LoRA / huấn luyện model.
- ❌ Hệ thống multi-agent, agent tự lập kế hoạch nhiều bước, gọi tool phức tạp (để dành cho Project 2).
- ❌ Đăng nhập, quản lý người dùng, phân quyền, thanh toán.
- ❌ Lưu lịch sử hội thoại dài hạn / memory nhiều phiên (chỉ cần hội thoại trong 1 phiên).
- ❌ Giọng nói, hình ảnh, đa phương thức.
- ❌ Crawl tự động định kỳ, deploy cloud production, autoscaling.
- ❌ UI cầu kỳ (animation, theme). Streamlit mặc định là đủ.
- ❌ Hỗ trợ nhiều LLM provider. Chỉ Gemini, nhưng code đi qua interface `LLMClient` để dễ thay.
- ❌ Đa ngôn ngữ. Câu hỏi và câu trả lời bằng tiếng Anh, vì dữ liệu gốc là tiếng Anh.

## 6. Ràng buộc
- Chạy được trên laptop cá nhân (không GPU), chi phí API thấp (ưu tiên free tier).
- Dữ liệu gốc thuộc bản quyền tác giả: chỉ dùng cho mục đích học tập, **không commit dữ liệu gốc lên repo**; repo chỉ chứa script tải và link nguồn.
- `make check` chạy dưới 60 giây, không cần mạng.

## 7. Tiêu chí thành công của toàn project
- [ ] Hai chuyên gia chạy trên cùng một codebase, không có code riêng cho từng người.
- [ ] Đạt các ngưỡng "Target" trong `docs/EVAL_SPEC.md` ở phiên bản cuối.
- [ ] README có: sơ đồ kiến trúc, bảng benchmark ≥ 3 phiên bản, mục Error Analysis ≥ 5 case, hướng dẫn chạy.
- [ ] CI xanh; test coverage của `ingestion`, `persona`, `generation/guardrails` ≥ 80%.
