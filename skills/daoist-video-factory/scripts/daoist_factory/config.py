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
    _validate_config_schema(raw)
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


def _validate_config_schema(raw: dict[str, Any]) -> None:
    _require_mapping(raw, "project", "config.yaml")
    _require_mapping(raw, "brand", "config.yaml")
    video = _require_mapping(raw, "video", "config.yaml")
    _require_mapping(raw, "audio", "config.yaml")
    _require_mapping(raw, "budget", "config.yaml")
    _require_mapping(raw, "providers", "config.yaml")
    _require_mapping(raw, "provider_settings", "config.yaml")
    _validate_output_spec(video.get("output_spec"), "config.yaml 字段 video.output_spec")


def _validate_output_spec(value: Any, location: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{location} 必须是映射")

    required_types: dict[str, type | tuple[type, ...]] = {
        "width": int,
        "height": int,
        "aspect_ratio": str,
        "target_duration_seconds": (int, float),
        "allowed_duration_deviation_seconds": (int, float),
        "fps": int,
        "video_codec": str,
        "audio_codec": str,
        "audio_track_count": int,
    }
    for name, expected_type in required_types.items():
        if name not in value:
            raise ValueError(f"{location} 缺少字段: {name}")
        field_value = value[name]
        if isinstance(field_value, bool) or not isinstance(field_value, expected_type):
            raise ValueError(f"{location} 字段 {name} 类型无效")


def _require_mapping(raw: dict[str, Any], name: str, location: str) -> dict[str, Any]:
    if name not in raw:
        raise ValueError(f"{location} 缺少字段: {name}")
    value = raw[name]
    if not isinstance(value, dict):
        raise ValueError(f"{location} 字段 {name} 必须是映射")
    return value
