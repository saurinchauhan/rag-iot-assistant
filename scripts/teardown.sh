#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

log() { printf '\n\033[1;32m[teardown]\033[0m %s\n' "$*"; }

REMOVE_VOLUMES=false
for arg in "$@"; do
    [[ "$arg" == "--volumes" ]] && REMOVE_VOLUMES=true
done

log "Stopping Docker containers..."
if $REMOVE_VOLUMES; then
    docker compose -f docker/docker-compose.yml down -v
    log "Containers stopped and volumes removed (DB data deleted)."
else
    docker compose -f docker/docker-compose.yml down
    log "Containers stopped. DB data preserved. Use --volumes to also delete it."
fi
