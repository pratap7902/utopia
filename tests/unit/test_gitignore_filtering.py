import sys
import types
from unittest.mock import MagicMock

import subprocess


if "qdrant_client" not in sys.modules:
    qdrant_client = types.ModuleType("qdrant_client")

    class _DummyClient:  # minimal stub for tests
        def __init__(self, *args, **kwargs):
            pass

    qdrant_client.QdrantClient = _DummyClient
    sys.modules["qdrant_client"] = qdrant_client

    exceptions_module = types.ModuleType("qdrant_client.http.exceptions")

    class UnexpectedResponse(Exception):
        pass

    exceptions_module.UnexpectedResponse = UnexpectedResponse
    http_module = types.ModuleType("qdrant_client.http")
    http_module.exceptions = exceptions_module
    sys.modules["qdrant_client.http"] = http_module
    sys.modules["qdrant_client.http.exceptions"] = exceptions_module

    models_module = types.ModuleType("qdrant_client.models")

    class _Placeholder:  # used for all exported classes
        def __init__(self, *args, **kwargs):
            pass

    models_module.Distance = _Placeholder
    models_module.FieldCondition = _Placeholder
    models_module.Filter = _Placeholder
    models_module.MatchValue = _Placeholder
    models_module.PointStruct = _Placeholder
    models_module.VectorParams = _Placeholder
    sys.modules["qdrant_client.models"] = models_module


from utopia_indexer.indexers.hybrid import GraphVectorHybridIndexer


def test_discover_files_respects_gitignore(monkeypatch, tmp_path):
    repo_root = tmp_path / "repo"
    repo_root.mkdir()
    (repo_root / ".git").mkdir()

    tracked = repo_root / "keep.py"
    tracked.write_text("print('hi')\n", encoding="utf-8")
    ignored = repo_root / "ignored.py"
    ignored.write_text("print('skip')\n", encoding="utf-8")

    def fake_run(cmd, **kwargs):
        class Result:
            stdout = "keep.py\n"
            stderr = ""

        return Result()

    monkeypatch.setattr(subprocess, "run", fake_run)

    indexer = GraphVectorHybridIndexer(vector_store=MagicMock())
    discovered = list(indexer._discover_files(repo_root, (".py",)))

    assert repo_root / "keep.py" in discovered
    assert all(path != repo_root / "ignored.py" for path in discovered)
