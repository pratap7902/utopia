# Codebase Intelligence Platform Plan

## 1. Context & Motivation
- **Problem**: End-of-Call (EOC) incidents lack actionable self-serve remediation; engineers spend cycles rebuilding context scattered across Slack, GitHub, knowledge bases, and code repos.
- **Opportunity**: Build a code-aware knowledge stack that shifts low-signal EOCs back to operators via AlphaBot, while delivering rich, ready-to-use context to engineers when human intervention is needed.
- **Current assets**: Slack AlphaBot (RAG + GitHub integration) in `/code/automations` staging branch, Docker compose for Qdrant + Neo4j, early Python utilities (`graph_vector_config.py`, `qdrant_client.py`).
- **This workstream**: Ship a codebase indexer that transforms source repositories into queryable graph + vector representations to power historical lookups, fix suggestions, and LLM workflows.

## 2. Goals & Success Criteria
- **Primary goal**: Provide a reliable, up-to-date representation of multiple codebases (config + product) that can answer "where/how" questions about flows, errors, and fixes within seconds.
- **Success signals**:
  - MVP: Index >90% of the primary repo without manual curation; vector + graph stores remain consistent across reruns.
  - Beta: AlphaBot resolves >35% of config EOCs autonomously using indexed knowledge; engineers shave >50% off ramp-up time per ticket.
  - Reliability: Indexing jobs complete <30 min for a 1M LOC repo; lag between git main and index snapshot <4h.

## 3. Scope & Assumptions
- **In scope**: Python-first parsing, modular pipeline to add other languages, Qdrant for semantic search, Neo4j for structural relationships, embeddings via SentenceTransformers, optional LLM augmentation.
- **Out of scope (initially)**: In-place code execution, CI/CD integration, productionized auth, multi-tenant throttling, non-Python language support beyond metadata stubs.
- **Assumptions**: Dockerized infra (Qdrant/Neo4j) stays local or VPC; AlphaBot will call this service via internal API/SDK; network outbound restricted but model downloads pre-approved.

## 4. Actor Journeys
1. **Reporter (OP)**
   - Interacts with AlphaBot in Slack.
   - Receives self-serve remediation suggestions sourced from the knowledge graph/vector store.
   - Escalates only when recommendations fail.
2. **Engineer**
   - Gets enriched GitHub issue + Slack thread with relevant code snippets, historical fixes, config diffs, and guidance produced by querying the indexer.
   - Uses search/API to dive deeper.
3. **Agent/Automation**
   - Uses indexer SDK/API to answer how-to questions, generate diffs, or draft fixes.

## 5. Architectural North Star
```
┌────────────┐     ┌──────────────────────┐     ┌───────────────┐
│ Git Repos  │ ──▶ │ Ingestion Pipelines  │ ──▶ │ Storage Layer │
└────────────┘     │  - Git snapshot      │     │  - Qdrant     │
                    │  - AST & metadata    │     │  - Neo4j      │
                    │  - Documentation     │     └───────────────┘
                    └──────────────────────┘            │
                                                        ▼
                                              ┌────────────────────┐
                                              │ Query Layer & API │
                                              │  - Hybrid search  │
                                              │  - Graph walks    │
                                              │  - LLM adapters   │
                                              └────────────────────┘
                                                        │
                                                        ▼
                                              ┌────────────────────┐
                                              │ Channels/Clients  │
                                              │  - AlphaBot SDK   │
                                              │  - CLI / Notebooks│
                                              │  - Dashboards     │
                                              └────────────────────┘
```

### Core Components
1. **Ingestion Orchestrator**
   - Pulls/ensures git checkout, schedules parsing jobs, tracks run metadata.
   - Incremental mode: detect git diff, re-index touched files.

2. **Parsing & Enrichment**
   - AST-based entity extraction (functions, classes, config schemas).
   - Graph edges (call graph, ownership, config linkage).
   - Augment with documentation, changelog, and issue references.

3. **Vector Pipeline**
   - Chunking strategy tuned per language (docstrings, method bodies, config sections).
   - Embedding generation; signature caching to avoid recompute.

4. **Graph Pipeline**
   - Neo4j schema: `CodeEntity`, `ConfigEntity`, `Issue`, relationships `CALLS`, `USES_CONFIG`, `FIXED_BY`.
   - Expose derived analytics (complexity, churn, incident frequency).

5. **Serving Layer**
   - Hybrid retrieval API merging vector search with graph context.
   - Named queries: "show me flows touching menu sync", "what changed since last fix".
   - Rate-limited endpoints for Slack/AlphaBot; richer SDK for notebooks.

6. **Observability & Governance**
   - Indexing run history, failure alerts, embedding drift detection.
   - Data freshness dashboard; audit log of automated recommendations.

## 6. Implementation Roadmap
### Phase 0 – Foundation (Week 0-1)
- Align stakeholders; freeze MVP scope (Python-focused, manual trigger CLI + FastAPI search endpoint).
- Stand up repo skeleton (pkg structure, config, docker compose, Makefile, docs).
- Surface plan to partner teams (AlphaBot, Platform).

### Phase 1 – Local MVP (Week 1-3)
- Implement Python AST parser + chunker (functions/classes/modules).
- Integrate SentenceTransformer embeddings; store in Qdrant.
- Mirror entities to Neo4j (call graph only) with idempotent writes.
- Ship CLI for `index` + `search` operations.
- Smoke-test on representative repos (config + product subset).

### Phase 2 – Service Layer (Week 3-4)
- Wrap hybrid search in FastAPI microservice (read-only endpoints).
- Add background job trigger (synchronous for now) to kick off indexing.
- Produce SDK helper for AlphaBot (lightweight client + response normalizer).
- Harden config management (pydantic settings, env overrides).

### Phase 3 – Incremental & Multi-Repo (Week 4-6)
- Implement git diff detection, partial reindex, and run manifests.
- Add repo registry (multiple codebases + config repos).
- Introduce metadata enrichments (owners, issue links, changelog).
- Basic health metrics (Prometheus exporter, run logs).

### Phase 4 – LLM Workflow Enablement (Week 6-8)
- Provide context assembly API for LLM (top-k + graph neighborhood bundling).
- Add query templates ("How to fix", "Common pitfalls").
- Guardrails for hallucination (confidence scoring, fallback messaging).
- Evaluate caching strategies & cost controls.

### Phase 5 – Operationalization (Ongoing)
- CI/CD integration, scheduled indexing, build pipelines.
- Security hardening (auth, RBAC, data retention policies).
- Scale/perf tuning, add language plugins (JS/TS, Kotlin), extend call graph coverage.

## 7. Workstreams & Ownership
1. **Indexer Core** – AST parsing, embeddings, stores (core engineering).
2. **Service & SDK** – FastAPI, client libraries, Slack integration (platform/devx).
3. **Data Lifecycle** – Git integration, incremental updates, run trackers (devops).
4. **LLM Workflow** – Prompt orchestration, evaluation (ml/ai team).
5. **Experience** – AlphaBot UX, report automation (product ops).

## 8. Infrastructure & Tooling Choices
- **Runtime**: Python 3.11+, packaging via `pyproject.toml` (PEP 621) or `requirements.txt` fallback.
- **Libraries**: `sentence-transformers`, `neo4j`, `qdrant-client`, `fastapi`, `pydantic-settings`, `typer` for CLI if scaling.
- **Storage**: Local Docker Compose for dev; plan for managed Qdrant/Neo4j in prod.
- **Task Execution**: Start synchronous; graduate to Celery/Dramatiq or Temporal for scheduled indexing once frequency climbs.
- **Infrastructure**: GitHub Actions for CI; optional Argo/Airflow for orchestrating nightly reindex.

## 8a. Multi-Repo Execution Model (Current Implementation)
- **Registry-driven ingestion**: `config/repos.yml` enumerates monolith + microservices, tracking service domain and dependencies.
- **Orchestrator**: `IndexingOrchestrator` hydrates the registry and drives `GraphVectorHybridIndexer` sequentially (single process for now) while sharing the Qdrant/Neo4j collection; collection reset occurs once per batch.
- **Repo-aware chunks**: Chunk ids and payloads are prefixed with `repo_id`, file paths stored relative to repo root, and Neo4j nodes carry `repo_id` metadata for cross-service traversal.
- **API/CLI integration**: Both surfaces accept `repo_id` to resolve paths via the registry; search endpoints can filter by repository for targeted responses.
- **Future refinements**: incremental git diff indexing, cross-repo dependency edges (`SERVICE` nodes), and parallel orchestration via worker pools.

## 9. Data Model Sketches
- `CodeEntity`: `{id, qualified_name, file_path, language, start_line, end_line, complexity, docstring}`.
- `ConfigEntity`: Config key-value, schema type, owning service.
- `Incident`: GitHub issue/Slack thread id, severity, resolution snippet.
- Relationships: `CALLS`, `USES_CONFIG`, `MENTIONS_INCIDENT`, `RESOLVED_BY`.

## 10. Testing & Validation Strategy
- Unit tests: AST parsing, chunking, embedding dimension, Qdrant payloads.
- Integration tests: Index + query on fixture repo, ensure deterministic ids.
- Load tests: Search latency under concurrent requests, embedding throughput.
- Evaluation dataset: Curated queries mapped to expected file/function hits.

## 11. Risks & Mitigations
| Risk | Impact | Mitigation |
|------|--------|------------|
| Model drift / embed quality | Poor retrieval relevance | Periodic eval set, consider fine-tuning |
| Large repos drain resources | Index job timeouts | Streaming ingestion, chunk caching, distributed workers |
| Neo4j bottleneck | Slow graph lookups | Precompute neighborhoods, apply caching, evaluate Memgraph |
| Slack autop-run failure | Breaks OP experience | Provide fallback knowledge base, degrade gracefully |
| Security (code exposure) | Sensitive data leak | Access controls, scoped tokens, encryption at rest |

## 12. Open Questions
- How many repos and languages must MVP support? Are there closed-source vendor configs needing different handling?
- Preferred deployment (local agent vs centralized service)?
- Should AlphaBot trigger indexing or rely on scheduled pipeline?
- Observability expectations (SLOs, alerting channels)?

## 13. Immediate Next Steps
1. Finalize repo template (see below) + align dependencies.
2. Implement MVP indexer (parsing + Qdrant + Neo4j) with CLI harness.
3. Add FastAPI read endpoints + Slack/AlphaBot adapters.
4. Iterate with config team on high-value queries to validate coverage.

---

**Recommendation on Service Stack**
- A FastAPI microservice is suitable for the query layer (low-latency HTTP, async support, easy integration with AlphaBot, typed responses). Pair with a CLI/worker process for heavy indexing jobs.
- For future scaling, consider decoupling indexing into a task runner (Celery/Temporal) triggered via the API. FastAPI remains the control plane and read API.
- Supplement with a lightweight Python SDK for direct in-memory querying when embedding into notebooks or agent pipelines.
