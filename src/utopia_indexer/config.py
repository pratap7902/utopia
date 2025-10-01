"""Configuration models for the Utopia indexer stack."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict


@dataclass
class GraphVectorConfig:
    """Configuration for the combined graph + vector system."""

    # Qdrant configuration
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    collection_name: str = "code_chunks"

    # Neo4j configuration
    neo4j_url: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "coderag123"

    # Processing configuration
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    max_chunk_size: int = 8000
    batch_size: int = 25
    max_workers: int = 4

    # Graph analysis options
    include_call_graph: bool = True
    include_inheritance: bool = True
    include_data_flow: bool = True
    calculate_complexity: bool = True

    # Search configuration
    default_search_limit: int = 10
    max_graph_context: int = 5

    # Filesystem paths
    cache_dir: str = "~/Library/Caches/CodeRAG"
    data_dir: str = "~/Documents/CodeRAG"

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "GraphVectorConfig":
        data = dict(payload or {})
        if "cache_dir" in data:
            data["cache_dir"] = str(Path(data["cache_dir"]).expanduser())
        if "data_dir" in data:
            data["data_dir"] = str(Path(data["data_dir"]).expanduser())
        return cls(**data)


@dataclass
class OrchestratorConfig:
    """Scheduler/orchestrator configuration."""

    state_dir: str = "./state"
    default_branch: str = "main"
    concurrency: int = 1
    repo_registry: str = "config/repos.yml"

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "OrchestratorConfig":
        data = dict(payload or {})
        if "state_dir" in data:
            data["state_dir"] = str(Path(data["state_dir"]).expanduser())
        if "repo_registry" in data:
            data["repo_registry"] = str(Path(data["repo_registry"]).expanduser())
        return cls(**data)


@dataclass
class AppConfig:
    """Top-level application configuration bundle."""

    environment: str
    graph_vector: GraphVectorConfig
    orchestrator: OrchestratorConfig


__all__ = ["AppConfig", "GraphVectorConfig", "OrchestratorConfig"]
