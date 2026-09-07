# Convenience wrapper around uv. Every target below shows the raw uv
# command it runs, so Make is never required (spec §48).

.DEFAULT_GOAL := help
.PHONY: help install format lint format-check typecheck test eval check run \
        migrate migration docker-build docker-up docker-down

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Install locked dependencies (uv sync --frozen)
	uv sync --frozen

format: ## Rewrite code with the formatter (uv run ruff format .)
	uv run ruff format .

lint: ## Lint (uv run ruff check .)
	uv run ruff check .

format-check: ## Verify formatting without rewriting (uv run ruff format --check .)
	uv run ruff format --check .

typecheck: ## Strict mypy (uv run mypy src evals tests)
	uv run mypy src evals tests

test: ## Run the test suite with the deterministic provider (uv run pytest)
	uv run pytest

eval: ## Run behavioral evals cred-free (uv run python -m evals.run_evals)
	uv run python -m evals.run_evals

check: ## format-check + lint + typecheck + test + eval
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy src evals tests
	uv run pytest
	uv run python -m evals.run_evals

run: ## Local server on :8000 with the test provider
	PROVIDER_MODE=test \
		uv run uvicorn interview_generator.app:create_app --factory --host 127.0.0.1 --port 8000

migrate: ## Apply Alembic migrations (uv run alembic upgrade head)
	uv run alembic upgrade head

migration: ## Alias for migrate
	uv run alembic upgrade head

docker-build: ## Build the API image (docker compose build)
	docker compose build

docker-up: ## Start api + postgres + redis (docker compose up --build -d)
	docker compose up --build -d

docker-down: ## Stop the stack (docker compose down)
	docker compose down
