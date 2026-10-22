.PHONY: install ingest api web check evaluate

install:
	uv sync --project apps/api --locked
	npm ci --prefix apps/web

ingest:
	uv run --project apps/api support-ingest

api:
	AI_PROVIDER=mock uv run --project apps/api uvicorn ai_support_agent.main:app --host 127.0.0.1 --port 8000

web:
	npm run dev --prefix apps/web

check:
	uv run --project apps/api ruff format --check apps/api scripts
	uv run --project apps/api ruff check apps/api scripts
	uv run --project apps/api mypy --config-file apps/api/pyproject.toml apps/api/src
	uv run --project apps/api pytest apps/api/tests -q
	uv run --project apps/api python -m compileall -q apps/api/src
	npm run lint --prefix apps/web
	npm run typecheck --prefix apps/web
	npm test --prefix apps/web
	npm run build --prefix apps/web

evaluate:
	uv run --project apps/api support-evaluate
	uv run --project apps/api python scripts/plot_evaluation.py
