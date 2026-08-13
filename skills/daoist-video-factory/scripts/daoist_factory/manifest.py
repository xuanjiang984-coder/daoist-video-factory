"""Manifest persistence and strict forward-only workflow transitions."""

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


def load_manifest(path: Path) -> Manifest:
    """Load a mapping-based episode manifest and validate its workflow stage."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("manifest.yaml 顶层必须是映射")
    _stage_from(raw.get("stage"))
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

    history = manifest.raw.setdefault("history", [])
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
    tasks = manifest.raw.setdefault("tasks", [])
    if not isinstance(tasks, list):
        raise ValueError("manifest.tasks 必须是列表")
    tasks.append(asdict(task))
    return manifest


def mark_approval(manifest: Manifest, gate: str, actor: str, note: str) -> Manifest:
    """Record a human approval with its actor, note, and UTC timestamp."""
    approvals = manifest.raw.setdefault("approvals", {})
    if not isinstance(approvals, dict):
        raise ValueError("manifest.approvals 必须是映射")
    approvals[gate] = {
        "status": "approved",
        "actor": actor,
        "note": note,
        "at": _timestamp(),
    }
    return manifest


def _stage_from(value: Any) -> Stage:
    try:
        return Stage(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"无效的工作流状态: {value!r}") from error


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()
