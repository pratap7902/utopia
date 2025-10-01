"""Indexing orchestrator for multiple repositories."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Optional

from utopia_indexer.config import AppConfig
from utopia_indexer.indexers.hybrid import GraphVectorHybridIndexer, IndexingSummary
from utopia_indexer.pipelines.registry import RepositoryDescriptor, RepositoryRegistry


@dataclass
class OrchestratorResult:
    repo_id: str
    summary: IndexingSummary


class IndexingOrchestrator:
    """Coordinates indexing runs across the repository ecosystem."""

    def __init__(self, app_config: AppConfig) -> None:
        self.app_config = app_config
        self.registry = RepositoryRegistry(app_config.orchestrator.repo_registry)
        self.indexer = GraphVectorHybridIndexer(app_config.graph_vector)

    def run(self, repo_ids: Optional[Iterable[str]] = None, *, reset_collection: bool = False) -> Dict[str, IndexingSummary]:
        summaries: Dict[str, IndexingSummary] = {}
        selected = self.registry.select(repo_ids)
        reset_flag = reset_collection
        for descriptor in selected:
            summary = self.indexer.index_codebase(
                descriptor.expanded_path,
                reset_collection=reset_flag,
                repo_id=descriptor.repo_id,
            )
            summaries[descriptor.repo_id] = summary
            reset_flag = False
        return summaries

    def close(self) -> None:
        self.indexer.close()


__all__ = ["IndexingOrchestrator", "OrchestratorResult"]
