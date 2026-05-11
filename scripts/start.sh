#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# ── Docker / PostgreSQL ───────────────────────────────────────────────────────

CONTAINER_STATUS=$(docker inspect rag_postgres --format '{{.State.Status}}' 2>/dev/null || echo "missing")

if [ "$CONTAINER_STATUS" = "running" ]; then
    echo "==> PostgreSQL already running, skipping Docker start."
else
    echo "==> Starting Docker (PostgreSQL + pgvector)..."
    docker compose -f docker/docker-compose.yml up -d

    echo "==> Waiting for PostgreSQL to be ready..."
    for i in $(seq 1 30); do
        if docker exec rag_postgres pg_isready -U rag_user -d rag_iot -q 2>/dev/null; then
            echo "    PostgreSQL is ready."
            break
        fi
        if [ "$i" -eq 30 ]; then
            echo "ERROR: PostgreSQL did not become ready in time." >&2
            exit 1
        fi
        sleep 2
    done
fi

# ── Migrations ────────────────────────────────────────────────────────────────

PENDING=$(uv run alembic current 2>/dev/null | grep -c "(head)" || true)
if [ "$PENDING" -eq 1 ]; then
    echo "==> Migrations already at head, skipping."
else
    echo "==> Running migrations..."
    uv run alembic upgrade head
fi

# ── API server ────────────────────────────────────────────────────────────────

if curl -sf http://localhost:8000/health >/dev/null 2>&1; then
    echo "==> API server already running at http://localhost:8000"
    echo ""
    echo "    Open: http://localhost:8000"
else
    echo "==> Starting API server..."
    echo ""
    echo "    Open: http://localhost:8000"
    echo "    Stop: Ctrl+C"
    echo ""
    uv run uvicorn backend.api.main:app --reload --host 0.0.0.0 --port 8000
fi
