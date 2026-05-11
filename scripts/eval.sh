#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [ ! -d ".venv" ]; then
    echo "Error: .venv not found. Run ./scripts/setup.sh first." >&2
    exit 1
fi

# Usage:
#   ./scripts/eval.sh                        # full run with LLM, k=5
#   ./scripts/eval.sh --k 5 --no-llm        # retrieval-only (fast, no API cost)
#   ./scripts/eval.sh --k 10                 # larger retrieval window
#   ./scripts/eval.sh --dataset path/to.jsonl

uv run python -m evaluation.benchmark "$@"
