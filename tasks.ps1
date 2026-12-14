# Windows equivalent of the Makefile.
# Usage: ./tasks.ps1 check
#        ./tasks.ps1 ingest -Expert warren_buffett
#        ./tasks.ps1 eval-full -Version v2
param(
    [Parameter(Mandatory = $true)][string]$Task,
    [string]$Expert = "chip_huyen",
    [string]$Version = "v1_baseline"
)
$ErrorActionPreference = "Stop"

function Run([string]$cmd) {
    Write-Host ">> $cmd" -ForegroundColor Cyan
    Invoke-Expression $cmd
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

switch ($Task) {
    "install"        { Run "uv sync" }
    "install-graph"  { Run "uv sync --extra graph" }
    "check"          { Run "uv run ruff check ."; Run "uv run ruff format --check ."; Run "uv run pytest -m 'not live' -q" }
    "test-live"      { Run "uv run pytest -m live -q" }
    "ingest"         { Run "uv run python -m persona_llm.ingestion.cli --expert $Expert" }
    "index"          { Run "uv run python -m persona_llm.knowledge.cli --expert $Expert --config configs/$Version.yaml" }
    "eval-smoke"     { Run "uv run python -m persona_llm.evaluation.runner --config configs/$Version.yaml --smoke" }
    "eval-full"      { Run "uv run python -m persona_llm.evaluation.runner --config configs/$Version.yaml" }
    "eval-calibrate" { Run "uv run python -m persona_llm.evaluation.calibrate" }
    "api"            { Run "uv run uvicorn persona_llm.api.app:app --reload" }
    "ui"             { Run "uv run streamlit run src/persona_llm/ui/streamlit_app.py" }
    default          { Write-Error "Unknown task: $Task"; exit 1 }
}
