.PHONY: dev test test-unit test-integration lint migrate migrate-new docker-up docker-down clean eval eval-fast

dev:
	uv run uvicorn backend.api.main:app --reload --host 0.0.0.0 --port 8000

test:
	uv run pytest tests/ -v --cov=backend --cov-report=term-missing

test-unit:
	uv run pytest tests/unit/ -v

test-integration:
	uv run pytest tests/integration/ -v

lint:
	uv run ruff check backend/ tests/
	uv run ruff format --check backend/ tests/

migrate:
	uv run alembic upgrade head

migrate-new:
	uv run alembic revision --autogenerate -m "$(msg)"

docker-up:
	docker compose -f docker/docker-compose.yml up -d

docker-down:
	docker compose -f docker/docker-compose.yml down

eval:
	./scripts/eval.sh --k 5

eval-fast:
	./scripts/eval.sh --k 5 --no-llm

clean:
	./scripts/teardown.sh
