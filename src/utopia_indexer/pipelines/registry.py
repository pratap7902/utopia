"""Repository registry for multi-codebase indexing."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import yaml


@dataclass(frozen=True)
class RepositoryDescriptor:
    repo_id: str
    path: str
    service_domain: Optional[str] = None
    component_type: Optional[str] = None
    depends_on: List[str] | None = None

    @property
    def expanded_path(self) -> Path:
        return Path(self.path).expanduser().resolve()


class RepositoryRegistry:
    """Loads repository metadata for orchestrated indexing."""

    def __init__(self, config_path: str | Path) -> None:
        self.config_path = Path(config_path).expanduser().resolve()
        self._repos: Dict[str, RepositoryDescriptor] = self._load()

    def list_repositories(self) -> List[RepositoryDescriptor]:
        return list(self._repos.values())

    def get(self, repo_id: str) -> RepositoryDescriptor:
        try:
            return self._repos[repo_id]
        except KeyError as exc:  # pragma: no cover - defensive
            raise KeyError(f"Repository not defined in registry: {repo_id}") from exc

    def select(self, repo_ids: Iterable[str] | None) -> List[RepositoryDescriptor]:
        if not repo_ids:
            return self.list_repositories()
        return [self.get(repo_id) for repo_id in repo_ids]

    def _load(self) -> Dict[str, RepositoryDescriptor]:
        if not self.config_path.exists():
            raise FileNotFoundError(f"Repository registry not found: {self.config_path}")
        with self.config_path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        repositories = data.get("repositories", [])
        result: Dict[str, RepositoryDescriptor] = {}
        for item in repositories:
            descriptor = RepositoryDescriptor(
                repo_id=item["id"],
                path=item["path"],
                service_domain=item.get("service_domain"),
                component_type=item.get("component_type"),
                depends_on=item.get("depends_on", []) or [],
            )
            result[descriptor.repo_id] = descriptor
        return result


__all__ = ["RepositoryDescriptor", "RepositoryRegistry"]
