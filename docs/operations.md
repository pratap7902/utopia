# Operations Handbook

## Configuration Management
- Default configuration directory: `config/`. Override with `UTOPIA_CONFIG_DIR`.
- Environment selection via `UTOPIA_ENV` (`dev`, `staging`, `prod`). Defaults to `environment` key in `base.yml`.
- Nested overrides use double-underscore notation, e.g. `UTOPIA_GRAPH_VECTOR__QDRANT_URL`.
- Repository registry lives in `config/repos.yml`; update paths/service metadata here when onboarding new codebases.

## Local Development
1. Install dependencies: `pip install -e .` or `pip install -r requirements.txt`.
2. Launch infra: `docker-compose up -d`.
3. Run API locally: `scripts/run_api.sh` (auto-sets `UTOPIA_CONFIG_DIR`).
4. Execute CLI:
   - Index explicit path: `PYTHONPATH=src python -m utopia_indexer.cli.index ~/code/monolith --reset`.
   - Index via registry: `PYTHONPATH=src python -m utopia_indexer.cli.index --repo monolith --search "menu sync flow"`.

## Docker Image
- Build: `docker-compose build indexer`.
- Runtime env variables (handled by compose/Helm):
  - `QDRANT_URL`, `NEO4J_URL`, `NEO4J_USER`, `NEO4J_PASSWORD`.
  - `UTOPIA_ENV` (defaults to `dev`).

## Orchestrated Indexing
- Programmatic entrypoint: `IndexingOrchestrator(load_app_config()).run(repo_ids=[...], reset_collection=True)`.
- Runs once per repo, reusing a single collection. Collection reset happens on the first repo in the batch only.
- Search API supports `repo_id` filters for scoped queries.

## Observability (to implement next)
- Structured logging + metrics exporter planned; wire outputs to existing monitoring stack.
- `/health` now reports environment and dependency readiness; add `/metrics` in upcoming iteration.

## Production Checklist
- Provide Helm chart overlaying `config/prod.yml` and secrets.
- Configure CI pipeline to lint/test (`pytest`, `black`, `flake8`) and publish `utopia-indexer` image + wheel.
- Ensure Qdrant/Neo4j credentials are sourced from secret manager in deployment manifests.
