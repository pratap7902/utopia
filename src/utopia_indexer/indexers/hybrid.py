"""Graph + vector hybrid indexer implementation."""

from __future__ import annotations

import ast
import hashlib
import logging
import os
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from sentence_transformers import SentenceTransformer

from utopia_indexer.config import GraphVectorConfig
from utopia_indexer.storage.qdrant_store import CodeChunk, QdrantVectorStore

try:  # Optional dependency for graph enrichment
    from neo4j import Driver, GraphDatabase
except ImportError:  # pragma: no cover - Neo4j optional
    Driver = None  # type: ignore[assignment]
    GraphDatabase = None  # type: ignore[assignment]


DEFAULT_EXCLUDE_DIRS: Tuple[str, ...] = (
    ".git",
    "node_modules",
    "venv",
    "__pycache__",
    "build",
    "dist",
    "out",
    ".idea",
    ".vscode",
)

SUPPORTED_EXTENSIONS = {
    ".py": "python",
}


@dataclass
class ParsedEntity:
    chunk: CodeChunk
    qualified_name: str
    entity_type: str
    calls: List[str]


class PythonEntityVisitor(ast.NodeVisitor):
    """Extracts Python classes and functions into structured entities."""

    def __init__(self, absolute_path: Path, relative_path: str, source: str, repo_id: Optional[str]):
        self.absolute_path = absolute_path
        self.display_path = relative_path
        self.repo_id = repo_id
        self.source_lines = source.splitlines()
        self.entities: List[ParsedEntity] = []
        self._class_stack: List[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        qualified_name = self._build_qualified_name(node.name)
        content = self._slice_source(node)
        docstring = ast.get_docstring(node) or ""
        payload = self._payload(
            node=node,
            qualified_name=qualified_name,
            entity_type="class",
            docstring=docstring,
            content=content,
        )

        chunk = CodeChunk(
            id=self._chunk_id(node.lineno, node.end_lineno or node.lineno),
            content=payload,
            file_path=self.display_path,
            repo_id=self.repo_id,
            class_name=qualified_name,
            start_line=node.lineno,
            end_line=node.end_lineno,
            language="python",
            complexity=self._estimate_complexity(content),
        )
        self.entities.append(
            ParsedEntity(chunk=chunk, qualified_name=qualified_name, entity_type="class", calls=[])
        )

        self._class_stack.append(node.name)
        self.generic_visit(node)
        self._class_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        self._handle_function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:  # noqa: N802
        self._handle_function(node)

    # Internal helpers -----------------------------------------------------

    def _handle_function(self, node: ast.AST) -> None:
        name = getattr(node, "name", "<lambda>")
        qualified_name = self._build_qualified_name(name)
        content = self._slice_source(node)
        docstring = ast.get_docstring(node) or ""
        raw_calls = sorted({self._call_name(n) for n in ast.walk(node) if isinstance(n, ast.Call)})
        calls = [self._normalise_call_name(call) for call in raw_calls if call]

        payload = self._payload(
            node=node,
            qualified_name=qualified_name,
            entity_type="function",
            docstring=docstring,
            content=content,
            calls=calls,
        )
        chunk = CodeChunk(
            id=self._chunk_id(node.lineno, getattr(node, "end_lineno", node.lineno)),
            content=payload,
            file_path=self.display_path,
            repo_id=self.repo_id,
            function_name=qualified_name,
            class_name=".".join(self._class_stack) if self._class_stack else None,
            start_line=node.lineno,
            end_line=getattr(node, "end_lineno", None),
            language="python",
            complexity=self._estimate_complexity(content),
        )
        self.entities.append(
            ParsedEntity(chunk=chunk, qualified_name=qualified_name, entity_type="function", calls=calls)
        )

    def _payload(
        self,
        node: ast.AST,
        qualified_name: str,
        entity_type: str,
        docstring: str,
        content: str,
        calls: Optional[Sequence[str]] = None,
    ) -> str:
        header_lines = [
            f"File: {self.display_path}",
            f"Entity: {qualified_name}",
            f"Type: {entity_type}",
            f"Range: L{getattr(node, 'lineno', '?')} - L{getattr(node, 'end_lineno', '?')}",
        ]
        if docstring:
            header_lines.append("Docstring:\n" + docstring.strip())
        if calls:
            header_lines.append("Calls: " + ", ".join(calls))

        header = "\n".join(header_lines)
        snippet = content.strip() or content
        return f"{header}\n\n{snippet}"

    def _chunk_id(self, start: int, end: int) -> str:
        prefix = f"{self.repo_id}:" if self.repo_id else ""
        string_id = f"{prefix}{self.display_path}:{start}:{end}"
        # Convert to UUID for Qdrant compatibility (requires UUID or unsigned int)
        return str(uuid.UUID(hashlib.md5(string_id.encode()).hexdigest()))

    def _slice_source(self, node: ast.AST) -> str:
        start = getattr(node, "lineno", 1)
        end = getattr(node, "end_lineno", start)
        return "\n".join(self.source_lines[start - 1 : end])

    def _build_qualified_name(self, name: str) -> str:
        if self._class_stack:
            return ".".join(self._class_stack + [name])
        return name

    def _call_name(self, node: ast.Call) -> str:
        target = node.func
        if isinstance(target, ast.Attribute):
            return self._attribute_to_str(target)
        if isinstance(target, ast.Name):
            return target.id
        return ""

    def _attribute_to_str(self, node: ast.Attribute) -> str:
        parts: List[str] = []
        current: ast.AST = node
        while isinstance(current, ast.Attribute):
            parts.append(current.attr)
            current = current.value
        if isinstance(current, ast.Name):
            parts.append(current.id)
        return ".".join(reversed(parts))

    def _normalise_call_name(self, call: str) -> str:
        if not call:
            return ""
        if call.startswith("self.") and self._class_stack:
            return ".".join(self._class_stack + [call.split(".", 1)[1]])
        if call.startswith("cls.") and self._class_stack:
            return ".".join(self._class_stack + [call.split(".", 1)[1]])
        return call

    def _estimate_complexity(self, code: str) -> float:
        keywords = ("if", "for", "while", "and", "or", "elif", "case", "except")
        weight = sum(code.count(f" {kw} ") for kw in keywords)
        return float(max(1, weight + code.count("\n") / 5))


@dataclass
class IndexingSummary:
    chunks_indexed: int
    files_processed: int
    skipped_files: int
    qdrant_collection: str


class GraphVectorHybridIndexer:
    """Coordinates chunk extraction, embedding, and optional graph sync."""

    def __init__(
        self,
        config: Optional[GraphVectorConfig] = None,
        *,
        vector_store: Optional[QdrantVectorStore] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.config = config or GraphVectorConfig()
        self.logger = logger or logging.getLogger(__name__)
        self.vector_store = vector_store or QdrantVectorStore(
            url=self.config.qdrant_url,
            api_key=self.config.qdrant_api_key,
        )
        self.__embedding_model: Optional[SentenceTransformer] = None
        self._neo4j_driver: Optional[Driver] = self._init_neo4j_driver()
        self._current_repo_id: Optional[str] = None
        self._current_root: Optional[Path] = None

    # Public API ---------------------------------------------------------

    def index_codebase(
        self,
        codebase_path: str | os.PathLike[str],
        *,
        include_extensions: Optional[Sequence[str]] = None,
        reset_collection: bool = False,
        repo_id: Optional[str] = None,
    ) -> IndexingSummary:
        root = Path(codebase_path).expanduser().resolve()
        if not root.exists():
            raise FileNotFoundError(f"Codebase path not found: {root}")

        self._current_repo_id = repo_id
        self._current_root = root

        self.logger.info("=" * 70)
        self.logger.info("🚀 Starting indexing: %s", root)
        if repo_id:
            self.logger.info("📌 Repository ID: %s", repo_id)
        self.logger.info("=" * 70)

        parser_results: List[ParsedEntity] = []
        skipped = 0
        total_chunks = 0
        files: List[Path] = []

        try:
            extensions = tuple(include_extensions) if include_extensions else tuple(SUPPORTED_EXTENSIONS)
            files = list(self._discover_files(root, extensions))
            if not files:
                raise ValueError(f"No supported source files found in {root}")

            self.logger.info("📁 Discovered %d files to parse", len(files))

            for idx, path in enumerate(files, start=1):
                try:
                    file_chunks = self._parse_file(path)
                    parser_results.extend(file_chunks)
                    self.logger.info("  [%d/%d] ✓ %s (%d chunks)", idx, len(files), path, len(file_chunks))
                except Exception as exc:  # pragma: no cover - runtime diagnostics
                    skipped += 1
                    self.logger.warning("  [%d/%d] ✗ %s: %s", idx, len(files), path, exc)

            if not parser_results:
                raise RuntimeError("Parsing produced no code chunks")

            chunk_batches = self._prepare_chunks(parser_results)
            self.logger.info("📦 Generated %d total chunks across %d batches", len(parser_results), len(chunk_batches))

            if reset_collection:
                self.logger.info("🔄 Resetting collection '%s'", self.config.collection_name)
                self.vector_store.create_collection(
                    collection_name=self.config.collection_name,
                    vector_size=self._embedding_dimension,
                    force_recreate=True,
                )
            else:
                self.vector_store.create_collection(
                    collection_name=self.config.collection_name,
                    vector_size=self._embedding_dimension,
                )

            self.logger.info("🔢 Embedding and indexing chunks...")
            for batch_idx, batch_chunks in enumerate(chunk_batches, start=1):
                embeddings = self._embed_chunks([c.content for c in batch_chunks])
                self.vector_store.index_code_chunks(
                    collection_name=self.config.collection_name,
                    chunks=batch_chunks,
                    embeddings=embeddings,
                )
                total_chunks += len(batch_chunks)
                self.logger.info("  Batch %d/%d: indexed %d chunks (total: %d)",
                                batch_idx, len(chunk_batches), len(batch_chunks), total_chunks)

            if self._neo4j_driver and self._graph_enabled:
                self.logger.info("🕸️  Syncing graph relationships to Neo4j...")
                self._sync_graph(parser_results)
                self.logger.info("✓ Graph sync complete")

        finally:
            self._current_repo_id = None
            self._current_root = None

        self.logger.info("=" * 70)
        self.logger.info(
            "✅ Indexing complete – files: %d, chunks: %d, skipped: %d",
            len(files),
            total_chunks,
            skipped,
        )
        if skipped:
            self.logger.warning("⚠️  %d files were skipped due to errors", skipped)
        self.logger.info("Collection: %s", self.config.collection_name)
        self.logger.info("=" * 70)

        return IndexingSummary(
            chunks_indexed=total_chunks,
            files_processed=len(files),
            skipped_files=skipped,
            qdrant_collection=self.config.collection_name,
        )

    def hybrid_search_with_graph(
        self,
        query: str,
        *,
        limit: Optional[int] = None,
        min_score: float = 0.0,
        file_filter: Optional[str] = None,
        function_filter: Optional[str] = None,
        repo_filter: Optional[str] = None,
    ) -> List[Dict[str, object]]:
        limit = limit or self.config.default_search_limit
        embedding = self._embed_chunks([query])[0]
        results = self.vector_store.search_similar_code(
            collection_name=self.config.collection_name,
            query_embedding=embedding,
            limit=limit,
            file_filter=file_filter,
            function_filter=function_filter,
            repo_filter=repo_filter,
            min_score=min_score,
        )

        if not results or not (self._neo4j_driver and self._graph_enabled):
            return results

        enriched: List[Dict[str, object]] = []
        for item in results:
            graph_context = self._fetch_graph_context(item.get("id"))
            enriched.append({**item, "graph_context": graph_context})
        return enriched

    def close(self) -> None:
        if self._neo4j_driver:
            self._neo4j_driver.close()
            self._neo4j_driver = None

    # Internal helpers ---------------------------------------------------

    @property
    def _graph_enabled(self) -> bool:
        return any(
            [
                self.config.include_call_graph,
                self.config.include_inheritance,
                self.config.include_data_flow,
            ]
        )

    @property
    def _embedding_model(self) -> SentenceTransformer:
        if self.__embedding_model is None:
            self.__embedding_model = SentenceTransformer(self.config.embedding_model)
        return self.__embedding_model

    @property
    def _embedding_dimension(self) -> int:
        return int(self._embedding_model.get_sentence_embedding_dimension())

    def _init_neo4j_driver(self) -> Optional[Driver]:
        if not self._graph_enabled:
            return None
        if GraphDatabase is None:
            self.logger.warning("Neo4j driver not available; graph features disabled")
            return None
        try:
            return GraphDatabase.driver(
                self.config.neo4j_url,
                auth=(self.config.neo4j_user, self.config.neo4j_password),
            )
        except Exception as exc:  # pragma: no cover - runtime connectivity
            self.logger.warning("Neo4j connection failed: %s", exc)
            return None

    def _discover_files(self, root: Path, extensions: Sequence[str]) -> Iterable[Path]:
        git_files = self._git_tracked_files(root)
        if git_files is not None:
            for rel_path in git_files:
                path = root / rel_path
                if path.suffix in extensions and path.is_file():
                    yield path
            return

        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in DEFAULT_EXCLUDE_DIRS]
            for filename in filenames:
                path = Path(dirpath) / filename
                if path.suffix in extensions:
                    yield path

    def _git_tracked_files(self, root: Path) -> Optional[List[str]]:
        git_dir = root / ".git"
        if not git_dir.exists() or not git_dir.is_dir():
            return None

        try:
            result = subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "ls-files",
                    "--cached",
                    "--others",
                    "--exclude-standard",
                ],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except FileNotFoundError:
            self.logger.debug("git executable not found; falling back to filesystem walk")
            return None
        except subprocess.CalledProcessError as exc:
            self.logger.debug("git ls-files failed (%s); falling back to filesystem walk", exc.stderr.strip())
            return None

        files = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        return files or []

    def _parse_file(self, path: Path) -> List[ParsedEntity]:
        language = SUPPORTED_EXTENSIONS.get(path.suffix)
        if language == "python":
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source)
            display_path = self._relative_path(path)
            visitor = PythonEntityVisitor(path, display_path, source, self._current_repo_id)
            visitor.visit(tree)
            if not visitor.entities:
                string_id = f"{self._repo_prefix()}{display_path}:module"
                chunk = CodeChunk(
                    id=str(uuid.UUID(hashlib.md5(string_id.encode()).hexdigest())),
                    content=source,
                    file_path=display_path,
                    repo_id=self._current_repo_id,
                    language="python",
                    start_line=1,
                    end_line=source.count("\n") + 1,
                    complexity=float(max(1, source.count("\n") / 5)),
                )
                return [
                    ParsedEntity(
                        chunk=chunk,
                        qualified_name=path.stem,
                        entity_type="module",
                        calls=[],
                    )
                ]
            return visitor.entities
        raise ValueError(f"Unsupported file type: {path.suffix}")

    def _prepare_chunks(self, entities: List[ParsedEntity]) -> List[List[CodeChunk]]:
        batches: List[List[CodeChunk]] = []
        batch: List[CodeChunk] = []
        for entity in entities:
            for chunk in self._maybe_split_chunk(entity.chunk):
                batch.append(chunk)
                if len(batch) >= self.config.batch_size:
                    batches.append(batch)
                    batch = []
        if batch:
            batches.append(batch)
        return batches

    def _maybe_split_chunk(self, chunk: CodeChunk) -> List[CodeChunk]:
        if len(chunk.content) <= self.config.max_chunk_size:
            return [chunk]

        segments = self._split_text(chunk.content, self.config.max_chunk_size)
        results: List[CodeChunk] = []
        for index, segment in enumerate(segments):
            # Generate UUID for split chunks
            if index == 0:
                chunk_id = chunk.id
            else:
                # Create deterministic UUID for each split part
                repo_prefix = f"{chunk.repo_id}:" if chunk.repo_id else ""
                string_id = f"{repo_prefix}{chunk.file_path}:{chunk.start_line}:{chunk.end_line}:part{index}"
                chunk_id = str(uuid.UUID(hashlib.md5(string_id.encode()).hexdigest()))
            new_chunk = CodeChunk(
                id=chunk_id,
                content=segment,
                file_path=chunk.file_path,
                repo_id=chunk.repo_id,
                function_name=chunk.function_name,
                class_name=chunk.class_name,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                language=chunk.language,
                complexity=chunk.complexity,
            )
            results.append(new_chunk)
        return results

    def _split_text(self, text: str, max_size: int) -> List[str]:
        lines = text.splitlines()
        segments: List[str] = []
        current: List[str] = []
        length = 0
        for line in lines:
            line_len = len(line) + 1
            if current and length + line_len > max_size:
                segments.append("\n".join(current))
                current = []
                length = 0
            current.append(line)
            length += line_len
        if current:
            segments.append("\n".join(current))
        return segments or [text]

    def _relative_path(self, path: Path) -> str:
        if self._current_root is not None:
            try:
                return str(path.relative_to(self._current_root))
            except ValueError:  # pragma: no cover - fallback safety
                pass
        return str(path)

    def _repo_prefix(self) -> str:
        return f"{self._current_repo_id}:" if self._current_repo_id else ""

    def _embed_chunks(self, texts: Sequence[str]) -> np.ndarray:
        return self._embedding_model.encode(
            list(texts),
            batch_size=self.config.batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=True,
        )

    def _sync_graph(self, entities: List[ParsedEntity]) -> None:
        if not self._neo4j_driver:
            return

        by_file: Dict[str, List[ParsedEntity]] = {}
        for entity in entities:
            by_file.setdefault(entity.chunk.file_path, []).append(entity)

        with self._neo4j_driver.session() as session:
            for file_path, file_entities in by_file.items():
                session.execute_write(self._write_graph, file_path, file_entities)

    @staticmethod
    def _write_graph(tx, file_path: str, entities: List[ParsedEntity]) -> None:
        tx.run(
            "MATCH (n:CodeEntity {file_path: $file_path}) DETACH DELETE n",
            file_path=file_path,
        )

        id_map: Dict[str, str] = {}
        for entity in entities:
            chunk = entity.chunk
            tx.run(
                """
                MERGE (n:CodeEntity {id: $id})
                SET n += {
                    name: $name,
                    qualified_name: $qualified_name,
                    entity_type: $entity_type,
                    file_path: $file_path,
                    repo_id: $repo_id,
                    start_line: $start_line,
                    end_line: $end_line,
                    complexity: $complexity,
                    language: $language
                }
                """,
                id=chunk.id,
                name=chunk.function_name or chunk.class_name or Path(file_path).stem,
                qualified_name=entity.qualified_name,
                entity_type=entity.entity_type,
                file_path=file_path,
                repo_id=chunk.repo_id,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                complexity=chunk.complexity,
                language=chunk.language,
            )
            id_map[entity.qualified_name] = chunk.id

        for entity in entities:
            source_id = id_map.get(entity.qualified_name)
            if not source_id:
                continue
            for call in entity.calls:
                target_id = id_map.get(call)
                if not target_id:
                    continue
                tx.run(
                    """
                    MATCH (src:CodeEntity {id: $source_id})
                    MATCH (dst:CodeEntity {id: $target_id})
                    MERGE (src)-[:CALLS]->(dst)
                    """,
                    source_id=source_id,
                    target_id=target_id,
                )

    def _fetch_graph_context(self, chunk_id: Optional[str]) -> Dict[str, object]:
        if not (self._neo4j_driver and chunk_id):
            return {}
        with self._neo4j_driver.session() as session:
            record = session.run(
                """
                MATCH (n:CodeEntity {id: $id})
                OPTIONAL MATCH (n)-[:CALLS]->(callee)
                OPTIONAL MATCH (caller)-[:CALLS]->(n)
                RETURN n AS node,
                       collect(DISTINCT callee.qualified_name) AS callees,
                       collect(DISTINCT caller.qualified_name) AS callers
                """,
                id=chunk_id,
            ).single()
            if not record:
                return {}
            node = record["node"]
            return {
                "qualified_name": node["qualified_name"],
                "entity_type": node.get("entity_type"),
                "repo_id": node.get("repo_id"),
                "callers": [c for c in record["callers"] if c],
                "callees": [c for c in record["callees"] if c],
            }


__all__ = ["GraphVectorHybridIndexer", "IndexingSummary"]
