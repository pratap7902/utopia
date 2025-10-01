"""Configuration loading utilities with environment overlays."""

from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict

import yaml

from utopia_indexer.config import AppConfig, GraphVectorConfig, OrchestratorConfig

CONFIG_ENV_PREFIX = "UTOPIA_"
DEFAULT_CONFIG_DIR = Path("config")


def load_app_config(env: str | None = None, config_dir: str | Path | None = None) -> AppConfig:
    """Load configuration by merging base, environment overlay, and env vars."""

    config_root = Path(config_dir or os.getenv(f"{CONFIG_ENV_PREFIX}CONFIG_DIR", DEFAULT_CONFIG_DIR)).resolve()
    base_payload = _load_yaml(config_root / "base.yml")

    resolved_env = env or os.getenv(f"{CONFIG_ENV_PREFIX}ENV") or base_payload.get("environment", "dev")
    overlay_payload = _load_yaml(config_root / f"{resolved_env}.yml")

    merged: Dict[str, Any] = _deep_merge(base_payload, overlay_payload)
    merged["environment"] = resolved_env

    merged = _apply_environment_overrides(merged)

    graph_cfg = GraphVectorConfig.from_dict(merged.get("graph_vector", {}))
    orchestrator_cfg = OrchestratorConfig.from_dict(merged.get("orchestrator", {}))

    return AppConfig(
        environment=merged.get("environment", resolved_env),
        graph_vector=graph_cfg,
        orchestrator=orchestrator_cfg,
    )


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle) or {}
        if not isinstance(loaded, dict):
            raise ValueError(f"Configuration file must contain a mapping: {path}")
        return loaded


def _deep_merge(base: Dict[str, Any], overlay: Dict[str, Any]) -> Dict[str, Any]:
    result = deepcopy(base)
    for key, value in (overlay or {}).items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _apply_environment_overrides(payload: Dict[str, Any]) -> Dict[str, Any]:
    result = deepcopy(payload)
    for key, value in os.environ.items():
        if not key.startswith(CONFIG_ENV_PREFIX):
            continue
        path_tokens = key[len(CONFIG_ENV_PREFIX) :].lower().split("__")
        if not path_tokens:
            continue
        _set_nested(result, path_tokens, _coerce(value))
    return result


def _set_nested(container: Dict[str, Any], path_tokens: list[str], value: Any) -> None:
    cursor = container
    for token in path_tokens[:-1]:
        if token not in cursor or not isinstance(cursor[token], dict):
            cursor[token] = {}
        cursor = cursor[token]
    cursor[path_tokens[-1]] = value


def _coerce(value: str) -> Any:
    lowered = value.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value


__all__ = ["load_app_config"]
