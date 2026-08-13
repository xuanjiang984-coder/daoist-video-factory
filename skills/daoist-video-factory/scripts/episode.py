#!/usr/bin/env python3
"""Create, inspect, approve, and advance an episode manifest."""

from __future__ import annotations

import argparse
import copy
import json
import re
from pathlib import Path
from typing import Any

from daoist_factory import (
    load_config,
    load_manifest,
    mark_approval,
    save_manifest,
    transition,
)


SKILL_ROOT = Path(__file__).resolve().parents[1]
MANIFEST_TEMPLATE = SKILL_ROOT / "assets" / "project-template" / "manifest.template.yaml"
SAFE_SLUG = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff_-]+")
EPISODE_DIR = re.compile(r"^(\d{3})-")


def _slugify(title: str) -> str:
    slug = SAFE_SLUG.sub("-", title.strip()).strip("-_")
    if not slug:
        raise ValueError("标题不包含可用于目录名的字符")
    return slug


def _next_number(episodes_dir: Path) -> int:
    numbers = []
    if episodes_dir.is_dir():
        for child in episodes_dir.iterdir():
            match = EPISODE_DIR.match(child.name) if child.is_dir() else None
            if match:
                numbers.append(int(match.group(1)))
    number = max(numbers, default=0) + 1
    if number > 999:
        raise ValueError("期数已超过三位编号上限")
    return number


def new_episode(project_dir: str, title: str) -> Path:
    project_root = Path(project_dir).expanduser().resolve()
    config_path = project_root / "config.yaml"
    config = load_config(config_path)
    normalized_title = title.strip()
    if not normalized_title:
        raise ValueError("标题不得为空")
    slug = _slugify(normalized_title)
    episodes_dir = project_root / "episodes"
    number = _next_number(episodes_dir)
    episode_root = episodes_dir / f"{number:03d}-{slug}"
    if episode_root.exists():
        raise FileExistsError(f"期目录已存在: {episode_root}")

    manifest = load_manifest(MANIFEST_TEMPLATE)
    manifest.raw["episode"] = {
        "number": number,
        "title": normalized_title,
        "slug": slug,
    }
    manifest.raw["providers"] = copy.deepcopy(config.raw["providers"])
    manifest.raw["approved_output_spec"] = copy.deepcopy(
        config.raw["video"]["output_spec"]
    )
    manifest.raw["budget"] = {
        "currency": config.raw["budget"]["currency"],
        "limit": config.raw["budget"]["per_episode"],
        "spent": 0.0,
    }
    for relative in (
        "script",
        "prompts",
        "images/generated",
        "images/approved",
        "audio",
        "video/shots",
        "video/final",
        "subtitles",
        "qa",
        "export",
        "tmp",
    ):
        (episode_root / relative).mkdir(parents=True, exist_ok=False)
    manifest_path = episode_root / "manifest.yaml"
    save_manifest(manifest_path, manifest)
    return manifest_path


def _safe_task(task: Any) -> dict[str, Any]:
    if not isinstance(task, dict):
        return {"status": "invalid"}
    return {
        key: task.get(key)
        for key in (
            "provider",
            "kind",
            "task_id",
            "status",
            "estimated_cost",
            "actual_cost",
            "outputs",
            "error",
        )
        if key in task
    }


def status_payload(manifest_path: Path) -> dict[str, Any]:
    manifest = load_manifest(manifest_path)
    raw = manifest.raw
    asset_paths = []
    for asset in raw.get("assets", []):
        if isinstance(asset, dict) and isinstance(asset.get("path"), str):
            asset_paths.append(asset["path"])
        elif isinstance(asset, str):
            asset_paths.append(asset)
    return {
        "manifest": str(manifest_path.resolve()),
        "stage": raw["stage"],
        "approvals": raw["approvals"],
        "budget": raw["budget"],
        "tasks": [_safe_task(task) for task in raw.get("tasks", [])],
        "paths": asset_paths,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="管理道家视频期目")
    commands = parser.add_subparsers(dest="command", required=True)

    new_parser = commands.add_parser("new", help="新建一期")
    new_parser.add_argument("--project-dir", required=True)
    new_parser.add_argument("--title", required=True)

    status_parser = commands.add_parser("status", help="查看脱敏状态")
    status_parser.add_argument("--manifest", required=True)

    approve_parser = commands.add_parser("approve", help="批准指定审核节点")
    approve_parser.add_argument("--manifest", required=True)
    approve_parser.add_argument("--gate", required=True)
    approve_parser.add_argument("--actor", required=True)
    approve_parser.add_argument("--note", required=True)

    advance_parser = commands.add_parser("advance", help="按状态机向前推进")
    advance_parser.add_argument("--manifest", required=True)
    advance_parser.add_argument("--target", required=True)
    advance_parser.add_argument("--actor", required=True)
    advance_parser.add_argument("--note", required=True)

    args = parser.parse_args()
    try:
        if args.command == "new":
            print(new_episode(args.project_dir, args.title))
        else:
            manifest_path = Path(args.manifest).expanduser().resolve()
            if args.command == "status":
                print(json.dumps(status_payload(manifest_path), ensure_ascii=False, indent=2))
            else:
                manifest = load_manifest(manifest_path)
                if args.command == "approve":
                    mark_approval(manifest, args.gate, args.actor, args.note)
                else:
                    transition(manifest, args.target, args.actor, args.note)
                save_manifest(manifest_path, manifest)
                print(manifest_path)
    except (OSError, ValueError) as error:
        parser.exit(2, f"错误: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
