# syntax=docker/dockerfile:1
FROM python:3.12-slim AS runtime

COPY --from=ghcr.io/astral-sh/uv:0.6 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install dependencies first for better layer caching
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy application code, expert personas, and experiment configs
COPY src/ ./src/
COPY experts/ ./experts/
COPY configs/ ./configs/

RUN uv sync --frozen --no-dev \
    && mkdir -p /app/data/processed /app/data/index /app/data/reports \
    && useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

# Default to FastAPI server. Override CMD to run Streamlit UI:
#   docker run -p 8501:8501 --env-file .env <image> streamlit run src/persona_llm/ui/streamlit_app.py --server.address=0.0.0.0
CMD ["uvicorn", "persona_llm.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
