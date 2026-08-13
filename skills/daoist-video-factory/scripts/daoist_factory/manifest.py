"""Manifest persistence and strict forward-only workflow transitions."""

from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import yaml

from .models import Manifest, Stage, TaskRecord


ALLOWED_TRANSITIONS: dict[Stage, set[Stage]] = {
    Stage.INITIALIZED: {Stage.RESEARCH_OPTIONAL, Stage.SCRIPT_REVIEW},
    Stage.RESEARCH_OPTIONAL: {Stage.SCRIPT_REVIEW},
    Stage.SCRIPT_REVIEW: {Stage.STORYBOARD_REVIEW},
    Stage.STORYBOARD_REVIEW: {Stage.IMAGES_REVIEW},
    Stage.IMAGES_REVIEW: {Stage.VOICE_REVIEW},
    Stage.VOICE_REVIEW: {Stage.VIDEOS_REVIEW},
    Stage.VIDEOS_REVIEW: {Stage.FINAL_REVIEW},
    Stage.FINAL_REVIEW: {Stage.DELIVERY_READY},
    Stage.DELIVERY_READY: set(),
}

REQUIRED_APPROVAL_GATES = frozenset(
    {
        "script_review",
        "storyboard_review",
        "images_review",
        "voice_review",
        "videos_review",
        "cover_generation",
        "final_review",
    }
)
APPROVAL_STATUSES = frozenset({"pending", "approved"})


def load_manifest(path: Path) -> Manifest:
    """Load a mapping-based episode manifest and validate its workflow stage."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("manifest.yaml 顶层必须是映射")
    _validate_manifest_schema(raw)
    return Manifest(raw=raw)


def save_manifest(path: Path, manifest: Manifest) -> None:
    """Atomically replace a manifest with its YAML representation."""
    if not isinstance(manifest.raw, dict):
        raise ValueError("manifest 必须是映射")

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            yaml.safe_dump(
                manifest.raw,
                temporary_file,
                allow_unicode=True,
                default_flow_style=False,
                sort_keys=False,
            )
            temporary_file.flush()

        temporary_path.replace(path)
    except Exception:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def transition(manifest: Manifest, target: Stage | str, actor: str, note: str) -> Manifest:
    """Advance one permitted workflow stage and append an auditable history item."""
    current = _stage_from(manifest.raw.get("stage"))
    target_stage = _stage_from(target)
    if target_stage not in ALLOWED_TRANSITIONS[current]:
        raise ValueError(f"不允许状态转换: {current.value} -> {target_stage.value}")

    history = manifest.raw.get("history")
    if not isinstance(history, list):
        raise ValueError("manifest.history 必须是列表")
    manifest.raw["stage"] = target_stage.value
    history.append(
        {
            "from": current.value,
            "to": target_stage.value,
            "actor": actor,
            "note": note,
            "at": _timestamp(),
        }
    )
    return manifest


def append_task(manifest: Manifest, task: TaskRecord) -> Manifest:
    """Append a normalized provider task record to a manifest."""
    tasks = manifest.raw.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("manifest.tasks 必须是列表")
    tasks.append(asdict(task))
    return manifest


def mark_approval(manifest: Manifest, gate: str, actor: str, note: str) -> Manifest:
    """Record a human approval with its actor, note, and UTC timestamp."""
    approvals = manifest.raw.get("approvals")
    if not isinstance(approvals, dict):
        raise ValueError("manifest.approvals 必须是映射")
    normalized_gate = _normalized_required(gate, "审核节点")
    if normalized_gate not in REQUIRED_APPROVAL_GATES:
        raise ValueError(f"未知审核节点: {normalized_gate}")
    if normalized_gate not in approvals:
        raise ValueError(f"manifest.approvals 缺少审核节点: {normalized_gate}")
    normalized_actor = _normalized_required(actor, "审核人")
    normalized_note = _normalized_required(note, "审核说明")
    history = manifest.raw.get("history")
    if not isinstance(history, list):
        raise ValueError("manifest.history 必须是列表")

    previous = deepcopy(approvals[normalized_gate])
    approval = {
        "status": "approved",
        "actor": normalized_actor,
        "note": normalized_note,
        "at": _timestamp(),
    }
    approvals[normalized_gate] = approval
    history.append(
        {
            "event": "approval",
            "gate": normalized_gate,
            "previous": previous,
            "approval": deepcopy(approval),
            "actor": normalized_actor,
            "note": normalized_note,
            "at": approval["at"],
        }
    )
    return manifest


def _stage_from(value: Any) -> Stage:
    try:
        return Stage(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"无效的工作流状态: {value!r}") from error


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_manifest_schema(raw: dict[str, Any]) -> None:
    _validate_schema_version(raw)
    episode = _require_mapping(raw, "episode", "manifest.yaml")
    _require_stage(raw)
    approvals = _require_mapping(raw, "approvals", "manifest.yaml")
    providers = _require_mapping(raw, "providers", "manifest.yaml")
    budget = _require_mapping(raw, "budget", "manifest.yaml")
    _require_list(raw, "tasks", "manifest.yaml")
    _require_list(raw, "assets", "manifest.yaml")
    qa = _require_mapping(raw, "qa", "manifest.yaml")
    delivery = _require_mapping(raw, "delivery", "manifest.yaml")
    _require_list(raw, "history", "manifest.yaml")
    _validate_output_spec(raw.get("approved_output_spec"))
    _validate_episode(episode)
    _validate_approvals(approvals)
    _validate_providers(providers)
    _validate_fields(
        budget,
        {"currency": str, "limit": (int, float), "spent": (int, float)},
        "manifest.yaml 字段 budget",
    )
    _validate_fields(
        qa,
        {
            "spec": str,
            "freeze_detection": str,
            "ocr": str,
            "narration_duration": str,
            "bgm": str,
            "passed": bool,
        },
        "manifest.yaml 字段 qa",
    )
    _validate_fields(
        delivery,
        {"status": str, "directory": str},
        "manifest.yaml 字段 delivery",
    )


def _validate_schema_version(raw: dict[str, Any]) -> None:
    if "schema_version" not in raw:
        raise ValueError("manifest.yaml 缺少字段: schema_version")
    schema_version = raw["schema_version"]
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        raise ValueError("manifest.yaml 字段 schema_version 类型无效")
    if schema_version != 1:
        raise ValueError(f"不支持的 manifest schema_version: {schema_version}")


def _require_stage(raw: dict[str, Any]) -> None:
    if "stage" not in raw:
        raise ValueError("manifest.yaml 缺少字段: stage")
    _stage_from(raw["stage"])


def _require_mapping(raw: dict[str, Any], name: str, location: str) -> dict[str, Any]:
    if name not in raw:
        raise ValueError(f"{location} 缺少字段: {name}")
    value = raw[name]
    if not isinstance(value, dict):
        raise ValueError(f"{location} 字段 {name} 必须是映射")
    return value


def _require_list(raw: dict[str, Any], name: str, location: str) -> list[Any]:
    if name not in raw:
        raise ValueError(f"{location} 缺少字段: {name}")
    value = raw[name]
    if not isinstance(value, list):
        raise ValueError(f"{location} 字段 {name} 必须是列表")
    return value


def _validate_episode(episode: dict[str, Any]) -> None:
    required_types: dict[str, type] = {
        "number": int,
        "title": str,
        "slug": str,
    }
    for name, expected_type in required_types.items():
        if name not in episode:
            raise ValueError(f"manifest.yaml 字段 episode 缺少字段: {name}")
        value = episode[name]
        if isinstance(value, bool) or not isinstance(value, expected_type):
            raise ValueError(f"manifest.yaml 字段 episode.{name} 类型无效")


def _validate_approvals(approvals: dict[str, Any]) -> None:
    missing_gates = REQUIRED_APPROVAL_GATES.difference(approvals)
    if missing_gates:
        gates = ", ".join(sorted(missing_gates))
        raise ValueError(f"manifest.yaml 字段 approvals 缺少审核节点: {gates}")
    unknown_gates = set(approvals).difference(REQUIRED_APPROVAL_GATES)
    if unknown_gates:
        gates = ", ".join(sorted(str(gate) for gate in unknown_gates))
        raise ValueError(f"manifest.yaml 字段 approvals 包含未知审核节点: {gates}")
    for gate, record in approvals.items():
        if not isinstance(gate, str):
            raise ValueError("manifest.yaml 字段 approvals 的审核节点名称必须是文本")
        if not isinstance(record, dict):
            raise ValueError(f"manifest.yaml 审核节点 {gate} 必须是映射")
        for field_name in ("status", "actor", "note", "at"):
            if field_name not in record:
                raise ValueError(f"manifest.yaml 审核节点 {gate} 缺少字段: {field_name}")
        status = record["status"]
        if not isinstance(status, str):
            raise ValueError(f"manifest.yaml 审核节点 {gate}.status 类型无效")
        if status not in APPROVAL_STATUSES:
            raise ValueError(f"manifest.yaml 审核节点 {gate}.status 值无效")
        if not isinstance(record["actor"], str):
            raise ValueError(f"manifest.yaml 审核节点 {gate}.actor 类型无效")
        if not isinstance(record["note"], str):
            raise ValueError(f"manifest.yaml 审核节点 {gate}.note 类型无效")
        if record["at"] is not None and not isinstance(record["at"], str):
            raise ValueError(f"manifest.yaml 审核节点 {gate}.at 类型无效")
        if status == "approved":
            _normalized_required(record["actor"], f"manifest.yaml 审核节点 {gate}.actor")
            _normalized_required(record["note"], f"manifest.yaml 审核节点 {gate}.note")
            _validate_timestamp(record["at"], f"manifest.yaml 审核节点 {gate}.at")


def _validate_providers(providers: dict[str, Any]) -> None:
    for provider_name, record in providers.items():
        if not isinstance(provider_name, str):
            raise ValueError("manifest.yaml 字段 providers 的名称必须是文本")
        if not isinstance(record, dict):
            raise ValueError(f"manifest.yaml provider {provider_name} 必须是映射")


def _validate_output_spec(value: Any) -> None:
    location = "manifest.yaml 字段 approved_output_spec"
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


def _normalized_required(value: str, field_name: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} 必须是非空文本")
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name} 不得为空")
    return normalized


def _validate_timestamp(value: Any, location: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{location} 必须是非空时间戳")
    if "T" not in value:
        raise ValueError(f"{location} 必须是 ISO 8601 时间戳")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{location} 必须是 ISO 8601 时间戳") from error


def _validate_fields(
    mapping: dict[str, Any],
    required_types: dict[str, type | tuple[type, ...]],
    location: str,
) -> None:
    for name, expected_type in required_types.items():
        if name not in mapping:
            raise ValueError(f"{location} 缺少字段: {name}")
        if not _matches_type(mapping[name], expected_type):
            raise ValueError(f"{location} 字段 {name} 类型无效")


def _matches_type(value: Any, expected_type: type | tuple[type, ...]) -> bool:
    expected_types = expected_type if isinstance(expected_type, tuple) else (expected_type,)
    if isinstance(value, bool) and bool not in expected_types:
        return False
    return isinstance(value, expected_type)
