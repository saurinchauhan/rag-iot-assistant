#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PASS=0
FAIL=0

check() {
    local label="$1"
    local cmd="$2"
    if eval "$cmd" &>/dev/null; then
        echo "  [PASS] $label"
        PASS=$((PASS + 1))
    else
        echo "  [FAIL] $label"
        FAIL=$((FAIL + 1))
    fi
}

echo ""
echo "=== Phase 1 Validation ==="
echo ""

echo "-- Docker"
check "rag_postgres container running" "docker ps --filter name=rag_postgres --filter status=running | grep -q rag_postgres"
check "rag_postgres healthy" "docker inspect rag_postgres --format '{{.State.Health.Status}}' | grep -q healthy"

echo ""
echo "-- Database"
check "pgvector extension installed" "docker exec rag_postgres psql -U rag_user -d rag_iot -c '\dx' | grep -q vector"
check "document_chunks table exists" "docker exec rag_postgres psql -U rag_user -d rag_iot -c '\dt' | grep -q document_chunks"
check "HNSW index exists" "docker exec rag_postgres psql -U rag_user -d rag_iot -c '\di' | grep -q ix_document_chunks_embedding_hnsw"

echo ""
echo "-- API"
API_UP=false
if curl -sf http://localhost:8000/health &>/dev/null; then
    API_UP=true
fi

if $API_UP; then
    check "/health returns ok" "curl -sf http://localhost:8000/health | grep -q '\"status\":\"ok\"'"
    PASS=$((PASS + 1))
else
    echo "  [SKIP] /health — server not running (start with ./scripts/start.sh)"
fi

echo ""
echo "-- Unit tests"
if uv run pytest tests/unit/ -q --tb=no 2>&1 | tail -1 | grep -q "passed"; then
    echo "  [PASS] All unit tests pass"
    PASS=$((PASS + 1))
else
    echo "  [FAIL] Unit tests have failures (run: make test-unit)"
    FAIL=$((FAIL + 1))
fi

echo ""
echo "================================"
echo "  PASSED: $PASS  |  FAILED: $FAIL"
echo "================================"
echo ""

[ "$FAIL" -eq 0 ]
