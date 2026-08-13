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
    project = _require_mapping(raw, "project", "config.yaml")
    brand = _require_mapping(raw, "brand", "config.yaml")
    video = _require_mapping(raw, "video", "config.yaml")
    audio = _require_mapping(raw, "audio", "config.yaml")
    budget = _require_mapping(raw, "budget", "config.yaml")
    providers = _require_mapping(raw, "providers", "config.yaml")
    provider_settings = _require_mapping(raw, "provider_settings", "config.yaml")

    _validate_fields(project, {"name": str, "output_dir": str}, "config.yaml 字段 project")
    _validate_fields(
        brand,
        {"account_name": str, "seal_text": str, "intro": str},
        "config.yaml 字段 brand",
    )
    _validate_fields(
        video,
        {
            "aspect_ratio": str,
            "resolution": str,
            "duration_seconds": (int, float),
            "shot_count": int,
        },
        "config.yaml 字段 video",
    )
    _validate_fields(
        audio,
        {"voice_id": str, "bgm_path": str, "bgm_volume": (int, float)},
        "config.yaml 字段 audio",
    )
    _validate_fields(
        budget,
        {"currency": str, "per_episode": (int, float)},
        "config.yaml 字段 budget",
    )
    _validate_fields(
        providers,
        {"image": str, "video": str, "speech": str, "asr": str, "vision": str},
        "config.yaml 字段 providers",
    )
    _validate_output_spec(video.get("output_spec"), "config.yaml 字段 video.output_spec")
    _validate_provider_settings(provider_settings)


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


def _validate_provider_settings(settings: dict[str, Any]) -> None:
    base_schema = {
        "api_key_env": str,
        "base_url": str,
        "model": str,
        "capabilities": dict,
    }
    provider_schemas: dict[str, dict[str, type | tuple[type, ...]]] = {
        "duomi_image": {
            **base_schema,
            "submit_path": str,
            "status_path": str,
            "size": str,
            "n": int,
        },
        "duomi_video": {
            **base_schema,
            "submit_path": str,
            "status_path": str,
            "field_mapping": dict,
        },
        "dashscope_speech": base_schema,
        "dashscope_asr": base_schema,
        "dashscope_vision": base_schema,
        "custom_image": {
            **base_schema,
            "submit_path": str,
            "status_path": str,
            "field_mapping": dict,
        },
        "custom_video": {
            **base_schema,
            "submit_path": str,
            "status_path": str,
            "field_mapping": dict,
        },
    }
    for provider_name, schema in provider_schemas.items():
        provider = _require_mapping(settings, provider_name, "config.yaml 字段 provider_settings")
        location = f"config.yaml 字段 provider_settings.{provider_name}"
        _validate_fields(provider, schema, location)
        _validate_capabilities(provider["capabilities"], f"{location}.capabilities")


def _validate_capabilities(value: Any, location: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{location} 必须是映射")
    _validate_fields(
        value,
        {
            "kinds": list,
            "aspect_ratios": list,
            "resolutions": list,
            "max_duration_seconds": (int, float, type(None)),
            "supports_reference_image": (bool, type(None)),
            "asynchronous": (bool, type(None)),
            "returns_task_id": (bool, type(None)),
            "returns_cost": (bool, type(None)),
            "may_watermark": (bool, type(None)),
        },
        location,
    )
    for field_name in ("kinds", "aspect_ratios", "resolutions"):
        if not all(isinstance(item, str) for item in value[field_name]):
            raise ValueError(f"{location} 字段 {field_name} 必须是文本列表")


def _validate_fields(
    mapping: dict[str, Any],
    required_types: dict[str, type | tuple[type, ...]],
    location: str,
) -> None:
    for name, expected_type in required_types.items():
        if name not in mapping:
            raise ValueError(f"{location} 缺少字段: {name}")
        field_value = mapping[name]
        if not _matches_type(field_value, expected_type):
            raise ValueError(f"{location} 字段 {name} 类型无效")


def _matches_type(value: Any, expected_type: type | tuple[type, ...]) -> bool:
    expected_types = expected_type if isinstance(expected_type, tuple) else (expected_type,)
    if isinstance(value, bool) and bool not in expected_types:
        return False
    return isinstance(value, expected_type)
