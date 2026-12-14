# ARCHITECTURE — Expert Persona LLM

## 1. Tổng quan luồng

```mermaid
flowchart LR
    subgraph Offline["Offline: make ingest / make index"]
        R["data/raw/expert_id"] --> L["Loaders: md / html / pdf"]
        L --> V["Validator"]
        V -->|"valid docs"| C["Chunker"]
        V -->|"issues"| VR["data/reports/validation_expert_id.md"]
        C --> P["data/processed/expert_id/chunks.jsonl"]
        P --> KS[("KnowledgeStore: Chroma / Hybrid / LightRAG")]
    end
    subgraph Online["Online: ExpertChat.ask"]
        Q["Question"] --> RW["Query rewrite (optional, LIGHT_MODEL)"]
        RW --> RET["KnowledgeStore.search"]
        RET --> G{"Guardrail: should_refuse?"}
        G -->|"yes"| REF["Refusal theo persona"]
        G -->|"no"| PB["PromptBuilder: persona + context + rules"]
        PB --> LLM["LLMClient (GEN_MODEL)"]
        LLM --> CV["Citation validator"]
        CV --> A["ExpertAnswer"]
    end
    Y["experts/expert_id.yaml"] --> PB
    Y --> REF
```

## 2. Cấu trúc thư mục

```
expert-persona-llm/
├── AGENTS.md  PROGRESS.md  README.md
├── docs/                      # PRD, ARCHITECTURE, DATA_SPEC, EVAL_SPEC, TASKS, DECISIONS
├── experts/                   # 1 YAML persona cho mỗi chuyên gia
│   ├── _template.yaml
│   ├── chip_huyen.yaml
│   └── warren_buffett.yaml
├── data/                      # (gitignored trừ .gitkeep)
│   ├── raw/<expert_id>/       # dữ liệu gốc đã tải về + manifest.jsonl
│   ├── processed/<expert_id>/ # documents.jsonl, chunks.jsonl
│   ├── reports/               # validation_<expert_id>.md
│   └── index/                 # Chroma / LightRAG storage
├── eval/
│   ├── golden_set.jsonl       # NGƯỜI DÙNG viết, AI không được sửa
│   ├── judge_calibration.jsonl# câu trả lời mẫu kèm nhãn của người dùng để kiểm tra judge
│   └── reports/               # <run_id>.md + <run_id>.json
├── configs/                   # v1_baseline.yaml, v2.yaml, ... (mỗi version 1 file, không sửa file cũ)
├── scripts/                   # download_data.py, ...
├── src/persona_llm/
│   ├── config.py              # Settings (pydantic-settings, đọc .env)
│   ├── llm/                   # LLMClient, Embedder, GeminiClient, FakeLLM, FakeEmbedder, Usage
│   ├── ingestion/             # models.py, loaders.py, validator.py, chunker.py, cli.py
│   ├── knowledge/             # base.py (KnowledgeStore), memory_store.py, chroma_store.py, hybrid_store.py, lightrag_store.py, cli.py (index)
│   ├── persona/               # schema.py (PersonaConfig), loader.py
│   ├── generation/            # models.py, prompt_builder.py, guardrails.py, answerer.py
│   ├── pipeline.py            # ExpertChat: điều phối duy nhất
│   ├── evaluation/            # schema.py (GoldenItem), metrics.py, judge.py, runner.py, report.py, calibrate.py, prompts/
│   ├── api/app.py             # FastAPI
│   └── ui/streamlit_app.py
├── tests/                     # unit test (không gọi mạng) + tests/fixtures/
├── Makefile  tasks.ps1  pyproject.toml  Dockerfile  .env.example
└── .github/workflows/ci.yml
```

## 3. Luật phụ thuộc (bắt buộc)

```mermaid
flowchart TD
    api["api / ui"] --> pipeline
    evaluation --> pipeline
    pipeline --> generation
    pipeline --> knowledge
    pipeline --> persona
    generation --> persona
    generation --> llm
    knowledge --> llm
    knowledge --> ingestion_models["ingestion.models"]
    generation --> ingestion_models
    ingestion --> config
    llm --> config
```

- `ingestion` KHÔNG import `knowledge`, `generation`, `pipeline`, `llm`.
- `persona` chỉ phụ thuộc pydantic/yaml, không import module nội bộ nào khác.
- `knowledge` không biết gì về persona hay prompt.
- Chỉ `pipeline.ExpertChat` được phép ghép retrieval + persona + generation.
- `api`, `ui`, `evaluation` chỉ dùng `ExpertChat`, không gọi thẳng vào store/LLM. (Ngoại lệ: `evaluation.judge` được dùng `llm` để chấm.)

## 4. Interface cốt lõi (contract — test trong `tests/` dựa vào các tên này)

```python
# persona_llm/ingestion/models.py
class Document(BaseModel):
    doc_id: str                 # duy nhất toàn hệ thống, VD "wb_letter_2008", "ch_2023_rlhf"
    expert_id: str
    title: str
    text: str
    format: Literal["markdown", "html", "pdf"]
    source_url: str
    published_date: date | None = None
    year: int | None = None

class Chunk(BaseModel):
    chunk_id: str               # f"{doc_id}::{index:04d}" — xác định, ổn định giữa các lần chạy
    doc_id: str
    expert_id: str
    text: str
    section: str | None = None  # heading gần nhất (markdown) nếu có
    title: str
    source_url: str
    year: int | None = None

# persona_llm/ingestion/validator.py
class Issue(BaseModel):
    doc_id: str
    code: Literal["EMPTY_TEXT", "TOO_SHORT", "DUPLICATE_ID", "DUPLICATE_TEXT",
                  "MISSING_METADATA", "ENCODING_ARTIFACT", "EXPERT_MISMATCH"]
    severity: Literal["error", "warning"]
    message: str

class ValidationReport(BaseModel):
    valid: list[Document]       # tài liệu không có issue mức "error"
    issues: list[Issue]
    def to_markdown(self) -> str: ...

def validate_documents(docs: list[Document], expert_id: str, min_chars: int = 200) -> ValidationReport: ...

# persona_llm/ingestion/chunker.py
def chunk_document(doc: Document, max_chars: int = 1500, overlap_chars: int = 200) -> list[Chunk]: ...

# persona_llm/llm/base.py
class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    model: str = ""

class LLMClient(Protocol):
    def generate(self, system: str, prompt: str, response_schema: type[BaseModel] | None = None) -> tuple[str, Usage]: ...

class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...

# persona_llm/llm/fake.py — dùng trong test
class FakeLLM:                  # trả về lần lượt các response định sẵn (hết thì lặp lại cái cuối)
    def __init__(self, responses: list[str] | None = None): ...
    calls: int                  # số lần generate() được gọi
    last_system: str            # system prompt của lần gọi gần nhất
    last_prompt: str            # user prompt của lần gọi gần nhất
    # generate() trả về (response, Usage(model="fake", latency_ms>=0))

class FakeEmbedder:             # vector xác định từ hash của text, không cần mạng

# persona_llm/knowledge/base.py
class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float                # chuẩn hoá về [0, 1], càng cao càng liên quan

class KnowledgeStore(Protocol):
    def add(self, chunks: list[Chunk]) -> None: ...
    def search(self, query: str, expert_id: str, k: int = 5,
               year: int | None = None) -> list[RetrievedChunk]: ...

# persona_llm/knowledge/memory_store.py — store đơn giản cho test (chấm điểm bằng overlap từ khoá)
class InMemoryStore: ...

# persona_llm/persona/schema.py + loader.py
class PersonaConfig(BaseModel): ...   # xem experts/_template.yaml; model_config extra="forbid"
    # validate: expert_id khớp ^[a-z0-9_]+$; refusal_message không rỗng; reasoning_framework >= 1 mục
def load_persona(path: str | Path) -> PersonaConfig: ...   # lỗi schema -> ValueError (ValidationError là subclass)

# persona_llm/generation/models.py
class Citation(BaseModel):
    chunk_id: str
    quote: str                  # đoạn trích NGUYÊN VĂN từ chunk

class ExpertAnswer(BaseModel):
    answer: str
    citations: list[Citation] = []
    refused: bool = False
    refusal_reason: str | None = None
    usage: Usage = Usage()

# persona_llm/generation/guardrails.py
def should_refuse(retrieved: list[RetrievedChunk], min_score: float) -> bool: ...
def invalid_citations(answer: ExpertAnswer, retrieved: list[RetrievedChunk]) -> list[str]: ...
    # trả về chunk_id của citation không hợp lệ: chunk_id không nằm trong retrieved,
    # hoặc quote không xuất hiện trong text của chunk (so sánh sau khi chuẩn hoá khoảng trắng, không phân biệt hoa thường)

# persona_llm/pipeline.py
class ExpertChat:
    def __init__(self, persona: PersonaConfig, store: KnowledgeStore, llm: LLMClient,
                 k: int = 5, min_score: float = 0.35): ...
    def ask(self, question: str, year: int | None = None) -> ExpertAnswer: ...
    # Nếu should_refuse → trả refusal theo persona, KHÔNG gọi LLM.
    # LLM trả JSON theo ExpertAnswer KHÔNG có `usage`; pipeline parse, bỏ citation sai, gắn usage.

# persona_llm/evaluation/schema.py
class GoldenItem(BaseModel): ...      # xem eval/README.md
def load_golden_set(path: str | Path, allow_todo: bool = False) -> list[GoldenItem]: ...
```

## 5. Thiết kế prompt (tách lớp)
Prompt được ghép từ các khối độc lập theo thứ tự cố định (để tận dụng cache và dễ thử nghiệm A/B):
1. **System – Persona block**: identity, voice, reasoning framework, answer rules (từ YAML, không đổi theo câu hỏi).
2. **System – Grounding rules**: chỉ dùng context đã cho; mọi khẳng định phải có citation; không đủ thông tin thì từ chối.
3. **Few-shot**: từ YAML (lấy từ văn bản gốc của chuyên gia, KHÔNG lấy từ golden set).
4. **Context block**: các chunk đã retrieve, mỗi chunk có `[chunk_id | title | year]`.
5. **User question**.
Output bắt buộc theo schema `ExpertAnswer` (structured output), sau đó chạy `invalid_citations`. Nếu có citation sai thì bỏ citation đó, ghi log và tính vào metric.

## 6. Các biến thể để benchmark
| Version | Store | Persona | Guardrail | Ghi chú |
|---|---|---|---|---|
| V1 baseline | Chroma vector | system prompt 1 câu | không | Naive RAG |
| V2 | Hybrid (BM25 + vector, RRF) | YAML đầy đủ + few-shot | ngưỡng score + citation check | |
| V3 | V2 + lọc theo năm + query rewrite | như V2 | như V2 | |
| V3-graph | LightRAG | như V2 | như V2 | thử nghiệm so sánh |
Các biến thể được chọn qua config (`configs/<version>.yaml` hoặc CLI flag), không phải bằng cách sửa code.
