"""FastAPI service exposing hybrid search capabilities."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from utopia_indexer.indexers.hybrid import GraphVectorHybridIndexer, IndexingSummary
from utopia_indexer.pipelines.orchestrator import IndexingOrchestrator
from utopia_indexer.pipelines.registry import RepositoryDescriptor, RepositoryRegistry
from utopia_indexer.settings import load_app_config

app = FastAPI(title="Utopia Code Indexer", version="0.2.0")


class SearchRequest(BaseModel):
    query: str = Field(..., description="Natural language or code query")
    limit: int = Field(10, ge=1, le=50)
    min_score: float = Field(0.0, ge=0.0, le=1.0)
    file_filter: Optional[str] = Field(None, description="Restrict matches to a file path")
    function_filter: Optional[str] = Field(None, description="Restrict matches to a function")
    repo_id: Optional[str] = Field(None, description="Restrict matches to a repository id")


class SearchHit(BaseModel):
    id: str
    score: Optional[float]
    file_path: str
    repo_id: Optional[str]
    function_name: Optional[str]
    class_name: Optional[str]
    start_line: Optional[int]
    end_line: Optional[int]
    language: Optional[str]
    complexity: Optional[float]
    content: str
    graph_context: Optional[dict] = None


class SearchResponse(BaseModel):
    results: List[SearchHit]


class IndexRequest(BaseModel):
    path: Optional[str] = Field(None, description="Path to the repository root")
    repo_id: Optional[str] = Field(None, description="Repository id defined in config/repos.yml")
    reset_collection: bool = False


class IndexResponse(BaseModel):
    chunks_indexed: int
    files_processed: int
    skipped_files: int
    collection: str


@lru_cache(maxsize=1)
def get_app_config():
    return load_app_config()


@lru_cache(maxsize=1)
def get_registry() -> RepositoryRegistry:
    return RepositoryRegistry(get_app_config().orchestrator.repo_registry)


@lru_cache(maxsize=1)
def get_orchestrator() -> IndexingOrchestrator:
    return IndexingOrchestrator(get_app_config())


def get_indexer() -> GraphVectorHybridIndexer:
    return get_orchestrator().indexer


@app.on_event("shutdown")
async def shutdown_event() -> None:
    get_orchestrator().close()


@app.get("/health")
async def health() -> dict:
    config = get_app_config()
    indexer = get_indexer()
    qdrant_ok = indexer.vector_store.health_check()
    graph_ok = indexer._neo4j_driver is not None if indexer._graph_enabled else None
    return {
        "status": "ok",
        "environment": config.environment,
        "qdrant": qdrant_ok,
        "neo4j": graph_ok,
    }


@app.post("/search", response_model=SearchResponse)
async def search(request: SearchRequest) -> SearchResponse:
    hits = get_indexer().hybrid_search_with_graph(
        request.query,
        limit=request.limit,
        min_score=request.min_score,
        file_filter=request.file_filter,
        function_filter=request.function_filter,
        repo_filter=request.repo_id,
    )
    return SearchResponse(results=[SearchHit(**hit) for hit in hits])


@app.post("/index", response_model=IndexResponse)
async def index_repo(request: IndexRequest) -> IndexResponse:
    repo_id: Optional[str] = None
    if request.repo_id:
        descriptor = _select_repository(request.repo_id)
        path = descriptor.expanded_path
        repo_id = descriptor.repo_id
    elif request.path:
        path = Path(request.path).expanduser().resolve()
        if not path.exists():
            raise HTTPException(status_code=400, detail=f"Path not found: {path}")
    else:
        raise HTTPException(status_code=400, detail="Either path or repo_id must be provided")

    summary: IndexingSummary = get_indexer().index_codebase(
        str(path),
        reset_collection=request.reset_collection,
        repo_id=repo_id,
    )
    return IndexResponse(
        chunks_indexed=summary.chunks_indexed,
        files_processed=summary.files_processed,
        skipped_files=summary.skipped_files,
        collection=summary.qdrant_collection,
    )


def _select_repository(repo_id: str) -> RepositoryDescriptor:
    try:
        return get_registry().get(repo_id)
    except KeyError as exc:  # pragma: no cover - runtime guard
        raise HTTPException(status_code=404, detail=f"Repository not found: {repo_id}") from exc
