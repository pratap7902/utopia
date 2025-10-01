#!/bin/bash
set -euo pipefail

# Start the FastAPI service with auto-reload for development.
export PYTHONPATH="$(pwd)/src:${PYTHONPATH:-}"
export UTOPIA_CONFIG_DIR="${UTOPIA_CONFIG_DIR:-$(pwd)/config}"
uvicorn utopia_indexer.service.api:app --reload --host 0.0.0.0 --port 8000
