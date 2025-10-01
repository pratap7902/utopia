#!/bin/bash
# Generic script to index an external repository.
# Usage: ./scripts/index_repo.sh /path/to/repo [--repo-id my-repo] [--reset]

set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: $0 <path-to-repo> [--repo-id <id>] [--reset]" >&2
    exit 1
fi

REPO_PATH="$1"
shift

RESET=false
REPO_ID=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --reset)
            RESET=true
            shift
            ;;
        --repo-id)
            if [[ $# -lt 2 ]]; then
                echo "--repo-id requires a value" >&2
                exit 1
            fi
            REPO_ID="$2"
            shift 2
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
    esac
done

if [ ! -d "$REPO_PATH" ]; then
    echo "Error: directory not found: $REPO_PATH" >&2
    exit 1
fi

REPO_NAME="$(basename "$REPO_PATH")"
REPO_ID="${REPO_ID:-$REPO_NAME}"
WORKSPACE_PATH="/workspace/$REPO_NAME"

LOG_DIR="$(pwd)/logs"
mkdir -p "$LOG_DIR"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
DEFAULT_LOG_FILE="$LOG_DIR/index_${REPO_ID}_${TIMESTAMP}.log"
LOG_FILE="${LOG_FILE:-$DEFAULT_LOG_FILE}"
SKIP_INFRA=${SKIP_INFRA:-false}

exec > >(tee -a "$LOG_FILE") 2>&1

echo "=========================================="
echo "$(date '+%Y-%m-%d %H:%M:%S')"
echo "Repository Path : $REPO_PATH"
echo "Repository ID   : $REPO_ID"
echo "Reset Collection: $RESET"
echo "Log File        : $LOG_FILE"
echo "=========================================="

declare LOG_PID=""
cleanup() {
    if [[ -n "$LOG_PID" ]]; then
        kill "$LOG_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT

wait_for_http() {
    local url="$1"
    local name="$2"
    local attempts=0
    until curl -sSf "$url" >/dev/null 2>&1; do
        attempts=$((attempts + 1))
        if [[ $attempts -ge 20 ]]; then
            echo "[$(date '+%H:%M:%S')] ❌ $name did not become ready" >&2
            exit 1
        fi
        echo "[$(date '+%H:%M:%S')] ⏳ waiting for $name..."
        sleep 3
    done
    echo "[$(date '+%H:%M:%S')] ✅ $name ready"
}

if [[ "$SKIP_INFRA" != "true" ]]; then
    echo "[$(date '+%H:%M:%S')] ▶ Starting infrastructure services"
    docker-compose up -d neo4j qdrant

    wait_for_http "http://localhost:6333/collections" "Qdrant"
    wait_for_http "http://localhost:7474" "Neo4j"

    echo "[$(date '+%H:%M:%S')] ▶ Streaming container logs (background)"
    docker-compose logs -f --tail 0 >> "$LOG_FILE" &
    LOG_PID=$!
fi

CMD=(docker-compose run --rm
     -v "$REPO_PATH:$WORKSPACE_PATH"
     -e UTOPIA_GRAPH_VECTOR__QDRANT_URL=http://qdrant:6333
     -e UTOPIA_GRAPH_VECTOR__NEO4J_URL=bolt://neo4j:7687
     -e UTOPIA_GRAPH_VECTOR__NEO4J_USER=neo4j
     -e UTOPIA_GRAPH_VECTOR__NEO4J_PASSWORD=coderag123
     -e UTOPIA_ENV=dev
     indexer
     python -m utopia_indexer.cli.index "$WORKSPACE_PATH" --repo-id "$REPO_ID")

if $RESET; then
    CMD+=(--reset)
fi

echo "[$(date '+%H:%M:%S')] ▶ Running indexing job"
"${CMD[@]}"
EXIT_CODE=$?

if [[ $EXIT_CODE -eq 0 ]]; then
    echo "[$(date '+%H:%M:%S')] ✅ Completed indexing for $REPO_ID"
else
    echo "[$(date '+%H:%M:%S')] ❌ Indexing failed for $REPO_ID (exit $EXIT_CODE)"
fi

exit $EXIT_CODE
