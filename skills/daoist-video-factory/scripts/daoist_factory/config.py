"""Configuration loading and safe environment-status reporting."""

import os
from pathlib import Path
from typing import Any, Sequence

import yaml

from .models import ProjectConfig


def load_config(path: Path) -> ProjectConfig:
    """Load a mapping-based project configuration from YAML."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("config.yaml 顶层必须是映射")
    return ProjectConfig(root=path.parent.resolve(), raw=raw)


def require_fields(config: ProjectConfig, dotted_names: Sequence[str]) -> None:
    """Raise when any named, nested configuration field is absent."""
    for dotted_name in dotted_names:
        value: Any = config.raw
        for part in dotted_name.split("."):
            if not isinstance(value, dict) or part not in value:
                raise ValueError(f"缺少配置字段: {dotted_name}")
            value = value[part]


def masked_environment(names: Sequence[str]) -> dict[str, str]:
    """Return environment variable presence without exposing their values."""
    return {
        name: "configured" if os.environ.get(name, "").strip() else "missing"
        for name in names
    }
