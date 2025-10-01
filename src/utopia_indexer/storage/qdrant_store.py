"""Qdrant vector store wrapper tailored for code chunks."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import UnexpectedResponse
from qdrant_client.models import Distance, FieldCondition, Filter, MatchValue, PointStruct, VectorParams


@dataclass
class CodeChunk:
    """Represents a code chunk and associated metadata."""

    id: str
    content: str
    file_path: str
    repo_id: str | None = None
    function_name: str | None = None
    class_name: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    language: str | None = None
    complexity: float | None = None


class QdrantVectorStore:
    """High-level Qdrant interface used by the hybrid indexer."""

    def __init__(self, url: str = "http://localhost:6333", api_key: Optional[str] = None):
        self.client = QdrantClient(url=url, api_key=api_key)
        self.logger = logging.getLogger(__name__)

    # Collection management -------------------------------------------------

    def create_collection(self, collection_name: str, vector_size: int = 384, force_recreate: bool = False) -> bool:
        try:
            if force_recreate:
                try:
                    self.client.delete_collection(collection_name)
                    self.logger.info("Deleted existing collection: %s", collection_name)
                except Exception:  # pragma: no cover - idempotent cleanup
                    pass

            self.client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )
            self.logger.info("Created collection %s (size=%s)", collection_name, vector_size)
            return True
        except UnexpectedResponse as exc:
            if "already exists" in str(exc):
                self.logger.debug("Collection %s already exists", collection_name)
                return True
            self.logger.error("Error creating collection %s: %s", collection_name, exc)
            return False
        except Exception as exc:  # pragma: no cover - runtime failure
            self.logger.error("Unexpected error creating collection: %s", exc)
            return False

    def delete_collection(self, collection_name: str) -> bool:
        try:
            self.client.delete_collection(collection_name)
            self.logger.info("Deleted collection %s", collection_name)
            return True
        except Exception as exc:
            self.logger.error("Error deleting collection %s: %s", collection_name, exc)
            return False

    def get_collection_info(self, collection_name: str) -> Dict[str, Any]:
        try:
            info = self.client.get_collection(collection_name)
            return {
                "status": info.status,
                "points_count": info.points_count,
                "vectors_count": info.vectors_count,
                "segments_count": info.segments_count,
                "config": {
                    "vector_size": info.config.params.vectors.size,
                    "distance": info.config.params.vectors.distance,
                },
            }
        except Exception as exc:
            self.logger.error("Failed to fetch collection info for %s: %s", collection_name, exc)
            return {}

    # Data operations -------------------------------------------------------

    def index_code_chunks(self, collection_name: str, chunks: List[CodeChunk], embeddings: np.ndarray) -> bool:
        try:
            points: List[PointStruct] = []
            for chunk, embedding in zip(chunks, embeddings, strict=True):
                payload = {
                    "content": chunk.content,
                    "file_path": chunk.file_path,
                    "repo_id": chunk.repo_id,
                    "function_name": chunk.function_name,
                    "class_name": chunk.class_name,
                    "start_line": chunk.start_line,
                    "end_line": chunk.end_line,
                    "language": chunk.language,
                    "complexity": chunk.complexity,
                }
                payload = {k: v for k, v in payload.items() if v is not None}

                points.append(
                    PointStruct(id=chunk.id, vector=embedding.tolist(), payload=payload)
                )

            self.client.upsert(collection_name=collection_name, points=points)
            self.logger.info("Indexed %s code chunks", len(points))
            return True
        except Exception as exc:
            self.logger.error("Error indexing code chunks: %s", exc)
            return False

    def search_similar_code(
        self,
        collection_name: str,
        query_embedding: np.ndarray,
        limit: int = 10,
        file_filter: str | None = None,
        function_filter: str | None = None,
        repo_filter: str | None = None,
        min_score: float = 0.0,
    ) -> List[Dict[str, Any]]:
        try:
            must_conditions: List[FieldCondition] = []
            if file_filter:
                must_conditions.append(FieldCondition(key="file_path", match=MatchValue(value=file_filter)))
            if function_filter:
                must_conditions.append(FieldCondition(key="function_name", match=MatchValue(value=function_filter)))
            if repo_filter:
                must_conditions.append(FieldCondition(key="repo_id", match=MatchValue(value=repo_filter)))

            filter_condition = Filter(must=must_conditions) if must_conditions else None

            results = self.client.search(
                collection_name=collection_name,
                query_vector=query_embedding.tolist(),
                limit=limit,
                query_filter=filter_condition,
                score_threshold=min_score,
            )

            formatted: List[Dict[str, Any]] = []
            for result in results:
                formatted.append(
                    {
                        "id": result.id,
                        "score": result.score,
                        "content": result.payload.get("content", ""),
                        "file_path": result.payload.get("file_path", ""),
                        "repo_id": result.payload.get("repo_id"),
                        "function_name": result.payload.get("function_name"),
                        "class_name": result.payload.get("class_name"),
                        "start_line": result.payload.get("start_line"),
                        "end_line": result.payload.get("end_line"),
                        "language": result.payload.get("language"),
                        "complexity": result.payload.get("complexity"),
                    }
                )
            return formatted
        except Exception as exc:
            self.logger.error("Error searching collection %s: %s", collection_name, exc)
            return []

    # Health ----------------------------------------------------------------

    def health_check(self) -> bool:
        try:
            self.client.get_collections()
            return True
        except Exception as exc:
            self.logger.error("Qdrant health check failed: %s", exc)
            return False


__all__ = ["CodeChunk", "QdrantVectorStore"]
