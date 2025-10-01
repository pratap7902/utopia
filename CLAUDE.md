# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Utopia is a codebase intelligence platform that indexes source code repositories into queryable graph + vector representations. It combines Neo4j (graph database) for structural relationships and Qdrant (vector database) for semantic search, powered by sentence transformers.

**Primary use case**: Enable AlphaBot to answer "where/how" questions about code flows, errors, and fixes by maintaining an up-to-date representation of multiple codebases.

## Development Commands

### Environment Setup
```bash
# Install dependencies
pip install -e .
# OR
pip install -r requirements.txt

# Start infrastructure (Neo4j + Qdrant)
docker-compose up -d

# Verify setup
python test_setup.py
```

### Running the Service
```bash
# Start FastAPI service (development mode with auto-reload)
./scripts/run_api.sh
# Service runs on http://localhost:8000

# Or manually:
export PYTHONPATH="$(pwd)/src"
export UTOPIA_CONFIG_DIR="$(pwd)/config"
uvicorn utopia_indexer.service.api:app --reload --host 0.0.0.0 --port 8000
```

### Indexing Operations
```bash
# Index a specific path (local development)
PYTHONPATH=src python -m utopia_indexer.cli.index /path/to/repo --reset

# Index via repository registry (defined in config/repos.yml)
PYTHONPATH=src python -m utopia_indexer.cli.index --repo monolith --search "menu sync flow"

# Index ANY external repository using Docker (RECOMMENDED - simplest approach)
./scripts/index_repo.sh /path/to/external/repo --reset

# Example:
./scripts/index_repo.sh /Users/me/code/periscope-service --reset
```

The `index_repo.sh` script automatically:
- Starts required services (neo4j + qdrant)
- Waits for services to be ready
- Runs indexing with proper environment variables
- Monitors logs in background
- Reports success/failure with helpful output

### Testing and Linting
```bash
# Run tests
pytest

# Format code
black src/

# Lint
flake8 src/
```

### Docker Operations
```bash
# Build indexer image (use --no-cache to ensure code changes are picked up)
docker-compose build --no-cache indexer

# Start infrastructure services only (neo4j + qdrant)
docker-compose up -d neo4j qdrant

# Start all services including API
docker-compose up -d

# Monitor logs (ALWAYS do this when starting containers or running jobs)
docker-compose logs -f &  # Run in background

# Check specific container logs
docker logs neo4j-code
docker logs qdrant-code
docker logs indexer-app  # Only exists if running `docker-compose up -d indexer`

# Stop containers (preserves data volumes)
docker-compose stop

# Restart stopped containers
docker-compose start

# Remove containers AND volumes (destructive - loses all data)
docker-compose down -v
```

**Important Notes**:
- **Always monitor logs**: Run `docker-compose logs -f` in background when starting containers or running indexing jobs
- **Indexer service**: The `indexer` container only runs persistently if you start it with `docker-compose up -d indexer` (runs FastAPI API). For indexing operations, use `docker-compose run --rm indexer python -m utopia_indexer.cli.index ...` which creates temporary containers
- **Stop vs Down**: Use `docker-compose stop` to preserve data volumes. Only use `docker-compose down -v` when you want to completely reset databases
- **Code changes**: After editing Python source files, rebuild with `docker-compose build --no-cache indexer` to ensure Docker picks up changes

## Architecture

### Core Components

**1. Ingestion Pipeline** (`src/utopia_indexer/indexers/hybrid.py`)
- `GraphVectorHybridIndexer`: Main indexer that coordinates AST parsing, embedding generation, and storage
- Python-focused parser using `ast` module to extract functions, classes, and call graphs
- Chunks code into semantically meaningful units (functions/classes) with metadata

**2. Storage Layer**
- **Qdrant** (`src/utopia_indexer/storage/qdrant_store.py`): Stores code embeddings as `CodeChunk` objects with metadata (file path, language, complexity, repo_id)
- **Neo4j** (integrated in hybrid indexer): Maintains structural relationships (CALLS, INHERITS, CONTAINS) and code entity nodes

**3. Orchestration** (`src/utopia_indexer/pipelines/`)
- `IndexingOrchestrator`: Coordinates multi-repository indexing runs
- `RepositoryRegistry`: Manages repo metadata from `config/repos.yml`
- Sequential processing with shared collection (reset on first repo only)

**4. Serving Layer** (`src/utopia_indexer/service/api.py`)
- FastAPI service exposing hybrid search endpoints
- Merges vector similarity search with graph context (related functions, call chains)
- Supports filtering by repo_id, file path, function name

**5. Configuration** (`src/utopia_indexer/config.py`, `src/utopia_indexer/settings.py`)
- Layered YAML configs: `config/base.yml` + environment overlays (`dev.yml`, `staging.yml`, `prod.yml`)
- Environment selection via `UTOPIA_ENV` (defaults to `dev`)
- Settings use double-underscore notation for nested overrides: `UTOPIA_GRAPH_VECTOR__QDRANT_URL`

### Multi-Repository Model

- **Registry-driven**: `config/repos.yml` lists all codebases with metadata (service_domain, component_type, dependencies)
- **Repo-aware chunks**: Chunk IDs prefixed with repo_id (`{repo}:{path}:{start}:{end}`)
- **Cross-service context**: Neo4j nodes carry `repo_id` for traversal; future work includes cross-repo dependency edges
- **Scoped queries**: Search API accepts `repo_id` filter for targeted responses

### Data Flow

```
Git Repos → IndexingOrchestrator
            ↓
    GraphVectorHybridIndexer (per repo)
      → Python AST Parser → CodeChunks → SentenceTransformer embeddings
                                         ↓
                                    Qdrant (vector storage)
      → Call graph extraction → Neo4j relationships
            ↓
    FastAPI Search API ← Hybrid retrieval (vector + graph)
            ↓
    AlphaBot / CLI / Notebooks
```

## Key Abstractions

**CodeChunk** (`storage/qdrant_store.py`): Represents a semantic code unit with:
- `id`: Unique identifier (`{repo_id}:{file_path}:{start_line}:{end_line}`)
- `content`: Source code text
- `file_path`: Relative to repo root
- `language`, `function_name`, `class_name`, `start_line`, `end_line`
- `complexity`: Cyclomatic complexity score
- `repo_id`: Source repository identifier

**ParsedEntity** (`indexers/hybrid.py`): Intermediate AST representation with:
- `chunk`: CodeChunk for vector storage
- `qualified_name`: Fully-qualified name (e.g., `module.Class.method`)
- `entity_type`: "function" or "class"
- `calls`: List of called function names for graph edges

**SearchHit** (`service/api.py`): Unified search result merging vector + graph:
- Vector search fields: `score`, `content`
- Metadata: `file_path`, `repo_id`, `function_name`, `class_name`, `language`, `complexity`
- Optional `graph_context`: Related entities from Neo4j neighborhood

## Environment Configuration

- `UTOPIA_CONFIG_DIR`: Config directory path (default: `./config`)
- `UTOPIA_ENV`: Environment name (default: `dev`)
- `QDRANT_URL`, `NEO4J_URL`, `NEO4J_USER`, `NEO4J_PASSWORD`: Database connections
- `EMBEDDING_MODEL`: Sentence transformer model (default: `sentence-transformers/all-MiniLM-L6-v2`)

Configuration precedence: Environment variables > `config/{env}.yml` > `config/base.yml`

## Important Implementation Notes

1. **Incremental indexing**: Currently full reindex only; git diff detection planned (see docs/production_readiness.md)

2. **Language support**: Python-only AST parser; other languages stored as file-level metadata stubs

3. **Collection lifecycle**: `reset_collection=True` on orchestrator first run clears all data; subsequent repos append to same collection

4. **Graph schema** (Neo4j):
   - Nodes: `CodeEntity` (functions/classes), `Module`, `File`
   - Relationships: `CALLS`, `INHERITS`, `CONTAINS`, `DEFINED_IN`
   - Properties include `repo_id`, `qualified_name`, `complexity`, `file_path`

5. **Embedding caching**: Models cached in `~/.cache/utopia-indexer` (configurable via `cache_dir`)

6. **Search strategy**: Hybrid retrieval first queries Qdrant by embedding similarity, then enriches top-k results with Neo4j graph context (callers, callees, related entities)

## Project Structure

```
utopia/
├── config/           # Layered YAML configs + repo registry
├── docs/             # HLD, operations, production readiness
├── scripts/          # Shell scripts (run_api.sh)
├── src/utopia_indexer/
│   ├── cli/          # CLI entrypoints (index.py)
│   ├── indexers/     # Core indexing logic (hybrid.py)
│   ├── pipelines/    # Orchestration (orchestrator.py, registry.py)
│   ├── service/      # FastAPI app (api.py)
│   ├── storage/      # Qdrant client wrapper (qdrant_store.py)
│   ├── config.py     # Data models for config
│   └── settings.py   # Config loading utilities
├── docker-compose.yml
├── Dockerfile
├── pyproject.toml
└── requirements.txt
```

## Testing Strategy

- Unit tests: AST parsing, chunking, embedding dimensions, Qdrant payload structure
- Integration tests: Index + query on fixture repo with deterministic IDs
- Load tests: Search latency under concurrent requests (planned)
- Setup verification: `python test_setup.py` checks Docker containers, DB connections, embedding model

## Future Roadmap (from docs/)

- **Phase 3**: Incremental indexing via git diff detection, run manifests
- **Phase 4**: LLM workflow integration (context assembly API, query templates, confidence scoring)
- **Phase 5**: CI/CD integration, multi-language support (JS/TS, Kotlin), RBAC, scheduled indexing

## Credentials (Development)

- Neo4j: `neo4j` / `coderag123` (bolt://localhost:7687)
- Qdrant: No auth (http://localhost:6333)
- **Production**: Use secret manager for all credentials, never commit to repo
