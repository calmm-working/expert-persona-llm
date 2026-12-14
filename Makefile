EXPERT ?= chip_huyen
VERSION ?= v1_baseline

.PHONY: install install-graph check test-live ingest index eval-smoke eval-full eval-calibrate api ui

install:
	uv sync

install-graph:
	uv sync --extra graph

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -m "not live" -q

test-live:
	uv run pytest -m live -q

ingest:
	uv run python -m persona_llm.ingestion.cli --expert $(EXPERT)

index:
	uv run python -m persona_llm.knowledge.cli --expert $(EXPERT) --config configs/$(VERSION).yaml

eval-smoke:
	uv run python -m persona_llm.evaluation.runner --config configs/$(VERSION).yaml --smoke

eval-full:
	uv run python -m persona_llm.evaluation.runner --config configs/$(VERSION).yaml

eval-calibrate:
	uv run python -m persona_llm.evaluation.calibrate

api:
	uv run uvicorn persona_llm.api.app:app --reload

ui:
	uv run streamlit run src/persona_llm/ui/streamlit_app.py
