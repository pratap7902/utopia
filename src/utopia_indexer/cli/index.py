"""Command-line interface for indexing and querying codebases."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from utopia_indexer.indexers.hybrid import GraphVectorHybridIndexer
from utopia_indexer.pipelines.registry import RepositoryRegistry
from utopia_indexer.settings import load_app_config


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Index a codebase into Qdrant/Neo4j")
    parser.add_argument("path", nargs="?", help="Path to the root of the codebase to index")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Drop and recreate the Qdrant collection before indexing",
    )
    parser.add_argument(
        "--search",
        metavar="QUERY",
        help="Optional query to run after indexing",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of search hits to return",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=0.0,
        help="Minimum similarity score threshold",
    )
    parser.add_argument(
        "--repo",
        help="Repository id defined in config/repos.yml",
    )
    parser.add_argument(
        "--repo-id",
        help="Assign a repository id when indexing by filesystem path",
    )
    parser.add_argument(
        "--env",
        help="Override the configuration environment (dev/staging/prod)",
    )
    parser.add_argument(
        "--config-dir",
        help="Path to configuration directory (defaults to ./config)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if not args.path and not args.repo:
        print("Either a filesystem path or --repo must be provided", file=sys.stderr)
        return 1

    app_config = load_app_config(env=args.env, config_dir=args.config_dir)
    repo_id = None

    if args.repo:
        registry = RepositoryRegistry(app_config.orchestrator.repo_registry)
        descriptor = registry.get(args.repo)
        codebase_path = descriptor.expanded_path
        repo_id = descriptor.repo_id
    else:
        codebase_path = Path(args.path).expanduser().resolve()
        if not codebase_path.exists():
            print(f"Path not found: {codebase_path}", file=sys.stderr)
            return 1
        repo_id = args.repo_id or codebase_path.name

    indexer = GraphVectorHybridIndexer(app_config.graph_vector)

    try:
        summary = indexer.index_codebase(
            str(codebase_path),
            reset_collection=args.reset,
            repo_id=repo_id,
        )
        print(
            json.dumps(
                {
                    "chunks_indexed": summary.chunks_indexed,
                    "files_processed": summary.files_processed,
                    "skipped_files": summary.skipped_files,
                    "collection": summary.qdrant_collection,
                },
                indent=2,
            )
        )

        if args.search:
            print("\nSearch results:\n----------------")
            results = indexer.hybrid_search_with_graph(
                args.search,
                limit=args.limit,
                min_score=args.min_score,
                repo_filter=repo_id,
            )
            for idx, item in enumerate(results, start=1):
                file_path = item.get("file_path", "<unknown>")
                score = item.get("score")
                score_display = f"{score:.3f}" if isinstance(score, (int, float)) else "n/a"
                print(f"{idx}. {file_path} (score={score_display})")
                if item.get("repo_id"):
                    print(f"   repo: {item['repo_id']}")
                if item.get("function_name"):
                    print(f"   function: {item['function_name']}")
                if item.get("graph_context"):
                    context = item["graph_context"]
                    callers = ", ".join(context.get("callers", [])) or "-"
                    callees = ", ".join(context.get("callees", [])) or "-"
                    print(f"   callers: {callers}")
                    print(f"   callees: {callees}")
                print()

    finally:
        indexer.close()

    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entry point
    raise SystemExit(main())
