#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

export PATH="/opt/homebrew/bin:/opt/homebrew/sbin:$HOME/.pyenv/bin:$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

log()  { printf '\n\033[1;32m[setup]\033[0m %s\n' "$*"; }
warn() { printf '\n\033[1;33m[warn]\033[0m %s\n' "$*"; }
die()  { printf '\n\033[1;31m[error]\033[0m %s\n' "$*" >&2; exit 1; }

# ── Step 1: Homebrew ──────────────────────────────────────────────────────────
log "Step 1/10 — Homebrew"
if ! command -v brew &>/dev/null; then
    log "Installing Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    eval "$(/opt/homebrew/bin/brew shellenv)"
else
    log "Homebrew: $(brew --version | head -1)"
fi

# ── Step 2: pyenv + Python 3.11 ───────────────────────────────────────────────
log "Step 2/10 — pyenv + Python 3.11"
if ! command -v pyenv &>/dev/null; then
    log "Installing pyenv..."
    brew install pyenv
fi
eval "$(pyenv init -)"
PYTHON_VERSION="3.11.9"
if ! pyenv versions --bare | grep -qx "$PYTHON_VERSION"; then
    log "Installing Python $PYTHON_VERSION (this may take a few minutes)..."
    pyenv install "$PYTHON_VERSION"
fi
pyenv local "$PYTHON_VERSION"
log "Python: $(python --version)"

# ── Step 3: uv ────────────────────────────────────────────────────────────────
log "Step 3/10 — uv"
if ! command -v uv &>/dev/null; then
    log "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi
log "uv: $(uv --version)"

# ── Step 4: Virtual environment + dependencies ────────────────────────────────
log "Step 4/10 — Virtual environment + dependencies"
uv venv .venv --python "$PYTHON_VERSION"
source .venv/bin/activate
uv pip install -e ".[dev]"
log "Dependencies installed."

# ── Step 5: .env file ─────────────────────────────────────────────────────────
log "Step 5/10 — Environment configuration"
if [ ! -f "$PROJECT_ROOT/.env" ]; then
    cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
    printf '\n\033[1;33m  ┌────────────────────────────────────────────────────────────┐\033[0m\n'
    printf '\033[1;33m  │ ACTION REQUIRED                                              │\033[0m\n'
    printf '\033[1;33m  │ Open .env and set your OPENAI_API_KEY before continuing.     │\033[0m\n'
    printf '\033[1;33m  └────────────────────────────────────────────────────────────┘\033[0m\n\n'
    read -rp "  Press ENTER once you have set OPENAI_API_KEY in .env..."
else
    log ".env already exists."
fi

# ── Step 6: Docker containers ─────────────────────────────────────────────────
log "Step 6/10 — Docker containers"
if ! command -v docker &>/dev/null; then
    die "Docker not found. Install Docker Desktop for Mac from https://www.docker.com/products/docker-desktop/"
fi
docker compose -f "$PROJECT_ROOT/docker/docker-compose.yml" pull --quiet
docker compose -f "$PROJECT_ROOT/docker/docker-compose.yml" up -d
log "Containers started."

# ── Step 7: Wait for PostgreSQL ───────────────────────────────────────────────
log "Step 7/10 — Waiting for PostgreSQL"
for i in $(seq 1 30); do
    if docker exec rag_postgres pg_isready -U rag_user -d rag_iot &>/dev/null 2>&1; then
        log "PostgreSQL is ready."
        break
    fi
    if [ "$i" -eq 30 ]; then
        die "PostgreSQL did not become ready in 150 seconds. Check: docker logs rag_postgres"
    fi
    printf "  waiting... (%ds)\r" "$((i * 5))"
    sleep 5
done

# ── Step 8: pgvector extension ────────────────────────────────────────────────
log "Step 8/10 — pgvector extension"
docker exec rag_postgres psql -U rag_user -d rag_iot \
    -c "CREATE EXTENSION IF NOT EXISTS vector;" > /dev/null
log "pgvector extension ready."

# ── Step 9: Alembic migrations ────────────────────────────────────────────────
log "Step 9/10 — Database migrations"
uv run alembic upgrade head
log "Database schema up to date."

# ── Step 10: Summary ──────────────────────────────────────────────────────────
log "Step 10/10 — Done!"
printf '\n\033[1;32m'
printf '  ╔═════════════════════════════════════════╗\n'
printf '  ║  RAG IoT Assistant — setup complete!   ║\n'
printf '  ╚═════════════════════════════════════════╝\n'
printf '\033[0m\n'
printf '  Next steps:\n'
printf '    make dev                                      → start the API\n'
printf '    make test                                     → run tests\n'
printf '    ./scripts/ingest.sh --url <url> --source <n> → ingest docs\n\n'
