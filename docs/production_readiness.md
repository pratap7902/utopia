# Production Hardening Blueprint

## 1. Configuration & Deployment Strategy
- **Layered settings**: introduce `config/base.yml`, environment overlays (`config/dev.yml`, `config/staging.yml`, `config/prod.yml`) and secrets file references. Runtime loads `config/<env>.yml` via `UTOPIA_ENV`, falling back to `dev`.
- **Secret management**: remove hard-coded credentials, rely on environment variables for `NEO4J_PASSWORD`, `QDRANT_API_KEY`, etc., with KMS/Vault in production.
- **Packaging**: move to `pyproject.toml` with PEP 621 metadata, break the repo into two distributions:
  1. `utopia-indexer-core` (parsers, vector/graph sync, data models).
  2. `utopia-indexer-service` (FastAPI, CLI, orchestrator) depending on core.
- **Container images**: publish images via CI to internal registry, enforce semver tags, supply Helm chart for deployment.

## 2. Multi-Repo Ecosystem Support
- **Repository registry**: new `config/repos.yml` describing each codebase (id, git URL/path, language mix, ownership, related services).
- **Indexing orchestrator**: `utopia_indexer/pipelines/orchestrator.py` to loop through repos, manage git checkout (local path or clone), determine diff scope (full vs incremental), and call `GraphVectorHybridIndexer` with repo context.
- **Cross-repo context**:
  - Prefix chunk ids with repo-id (`{repo}:{relative_path}:{start}:{end}`).
  - Add `repo_id`, `service_domain`, `component_type` to Qdrant payload and Neo4j nodes.
  - Representation of service links via `SERVICE` nodes + relationships (`DEPENDS_ON`, `CALLS_EXTERNAL`, `EMITS_EVENT`). Initial relationships defined in `repos.yml` until automatic discovery is implemented.
- **Incremental indexing**: plan for storing last indexed commit per repo (new `state/index_runs.json` or DB table) for diff-based runs.

## 3. Observability & Operations
- **Logging**: adopt structured logging (JSON) with correlation ids; integrate with FastAPI middlewares.
- **Metrics**: expose Prometheus metrics (index duration, chunk counts, search latency). Provide `/metrics` endpoint.
- **Tracing**: instrument with OpenTelemetry (OTLP exporter) for Slack↔Indexer trace continuity.
- **Health/Readiness**: extend `/health` to check dependency status, add `/readiness` for orchestrator backlog.
- **Alerting**: integrate with existing incident channels (PagerDuty/Slack) via metrics thresholds.

## 4. CI/CD & Quality Gates
- **Lint/test**: enforce via GitHub Actions (ruff/black/mypy, pytest), require green status before merge.
- **Container scan**: run Trivy/Grype on build, fail on critical vulnerabilities.
- **Release pipeline**: automatic version bumping, changelog generation, image push, Helm chart package update.

## 5. Security & Compliance
- **Access policies**: lock down network paths between indexer pods and data stores, use mTLS where possible.
- **Secrets**: rotate credentials per environment, avoid storing in repo.
- **Data retention**: define TTL for indexed data, support reindex + purge.

## 6. Next Engineering Steps
1. Implement configuration loader + environment overlays (tighten secrets).
2. Create repo registry & orchestrator scaffolding with multi-repo awareness.
3. Refactor packaging (pyproject, split modules) while preserving current functionality.
4. Add logging/metrics middlewares and Qdrant/Neo4j instrumentation.
5. Build CI workflow + Helm skeleton.
6. Pilot multi-repo indexing against monolith + 1 microservice to validate relationships.
