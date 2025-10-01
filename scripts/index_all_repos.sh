#!/bin/bash
# Index every repository under ~/code (or a custom root).
# Usage: ./scripts/index_all_repos.sh [code-root]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

CODE_ROOT="${1:-$HOME/code}"
if [ ! -d "$CODE_ROOT" ]; then
    echo "Code root not found: $CODE_ROOT" >&2
    exit 1
fi

LOG_DIR="$REPO_ROOT/logs"
mkdir -p "$LOG_DIR"
RUN_LOG="$LOG_DIR/index_all_$(date +%Y%m%d_%H%M%S).log"

echo "=========================================="
echo "Bulk indexing run"
echo "Code root : $CODE_ROOT"
echo "Log file  : $RUN_LOG"
echo "=========================================="

wait_for_http() {
    local url="$1"
    local name="$2"
    local attempts=0
    until curl -sSf "$url" >/dev/null 2>&1; do
        attempts=$((attempts + 1))
        if [[ $attempts -ge 20 ]]; then
            echo "[$(date '+%H:%M:%S')] ❌ $name did not become ready" | tee -a "$RUN_LOG" >&2
            exit 1
        fi
        echo "[$(date '+%H:%M:%S')] ⏳ waiting for $name..." | tee -a "$RUN_LOG"
        sleep 3
    done
    echo "[$(date '+%H:%M:%S')] ✅ $name ready" | tee -a "$RUN_LOG"
}

echo "[$(date '+%H:%M:%S')] ▶ Starting infrastructure services" | tee -a "$RUN_LOG"
COMPOSE_CMD=(docker-compose -f "$REPO_ROOT/docker-compose.yml")
"${COMPOSE_CMD[@]}" up -d neo4j qdrant

wait_for_http "http://localhost:6333/collections" "Qdrant"
wait_for_http "http://localhost:7474" "Neo4j"

"${COMPOSE_CMD[@]}" logs -f --tail 0 >> "$RUN_LOG" &
MASTER_LOG_PID=$!

declare -a REPOS
while IFS= read -r repo; do
    REPOS+=("$repo")
done < <(find "$CODE_ROOT" -maxdepth 1 -mindepth 1 -type d ! -name '.*' | sort)
TOTAL=${#REPOS[@]}
if [[ $TOTAL -eq 0 ]]; then
    echo "No repositories found under $CODE_ROOT" | tee -a "$RUN_LOG"
    kill "$MASTER_LOG_PID" 2>/dev/null || true
    exit 0
fi

SUCCESS=0
FAIL=0
for ((i=0; i<TOTAL; i++)); do
    REPO_PATH="${REPOS[$i]}"
    REPO_ID="$(basename "$REPO_PATH")"
    echo "[$(date '+%H:%M:%S')] ===== Indexing ($((i+1))/$TOTAL): $REPO_ID =====" | tee -a "$RUN_LOG"
    EXTRA_ARGS=(--repo-id "$REPO_ID")
    if [[ $i -eq 0 ]]; then
        EXTRA_ARGS+=(--reset)
    fi
    if LOG_FILE="$RUN_LOG" SKIP_INFRA=true ./scripts/index_repo.sh "$REPO_PATH" "${EXTRA_ARGS[@]}"; then
        SUCCESS=$((SUCCESS + 1))
    else
        FAIL=$((FAIL + 1))
    fi
    echo "" | tee -a "$RUN_LOG"
    sleep 2
done

kill "$MASTER_LOG_PID" 2>/dev/null || true

echo "[$(date '+%H:%M:%S')] ▶ Stopping infrastructure services" | tee -a "$RUN_LOG"
"${COMPOSE_CMD[@]}" stop >/dev/null 2>&1 || true

echo "==========================================" | tee -a "$RUN_LOG"
echo "Bulk indexing complete" | tee -a "$RUN_LOG"
echo "Successful : $SUCCESS" | tee -a "$RUN_LOG"
echo "Failed     : $FAIL" | tee -a "$RUN_LOG"
echo "Log file   : $RUN_LOG" | tee -a "$RUN_LOG"
echo "==========================================" | tee -a "$RUN_LOG"
