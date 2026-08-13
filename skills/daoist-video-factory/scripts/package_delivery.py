#!/usr/bin/env python3
"""Build a non-overwriting delivery package or list cleanup candidates."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

from PIL import Image

from daoist_factory import load_config, load_manifest, save_manifest, transition


APPROVED_STATUSES = {"approved", "accepted", "final"}
CLEANUP_STATUSES = {"temporary", "temp", "failed", "rejected", "superseded", "replaced"}
SAFE_TITLE = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff_-]+")


def _project_root(manifest_path: Path) -> Path:
    for parent in (manifest_path.parent, *manifest_path.parents):
        if (parent / "config.yaml").is_file():
            return parent.resolve()
    raise FileNotFoundError("无法从 manifest 定位项目 config.yaml")


def _entry_kind(entry: dict[str, Any]) -> str:
    return str(entry.get("kind") or entry.get("type") or entry.get("role") or "").strip().lower()


def _is_approved(entry: dict[str, Any]) -> bool:
    if str(entry.get("status", "")).strip().lower() in APPROVED_STATUSES or entry.get("approved") is True:
        return True
    review = entry.get("human_review")
    return isinstance(review, dict) and str(review.get("status", "")).lower() == "approved"


def _entry_path(entry: dict[str, Any], episode_root: Path) -> Path:
    raw = entry.get("path") or entry.get("file") or entry.get("output")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("资产记录缺少 path")
    path = Path(raw).expanduser()
    return (path if path.is_absolute() else episode_root / path).resolve()


def _single_asset(manifest: Any, kinds: set[str], episode_root: Path, label: str) -> tuple[dict[str, Any], Path]:
    entries = [
        entry
        for entry in manifest.raw.get("assets", [])
        if isinstance(entry, dict) and _entry_kind(entry) in kinds and _is_approved(entry)
    ]
    if len(entries) != 1:
        raise ValueError(f"需要且只能有一个已批准{label}，当前为 {len(entries)} 个")
    path = _entry_path(entries[0], episode_root)
    if not path.is_file():
        raise FileNotFoundError(f"{label}不存在: {path}")
    return entries[0], path


def _cover(manifest: Any, ratio: str, episode_root: Path) -> Path:
    entries = [
        entry
        for entry in manifest.raw.get("assets", [])
        if isinstance(entry, dict)
        and _entry_kind(entry) in {"cover", "cover_image"}
        and str(entry.get("aspect_ratio", "")) == ratio
        and _is_approved(entry)
    ]
    if len(entries) != 1:
        raise ValueError(f"已通过人工审核的 {ratio} 封面应且只能有 1 张")
    ocr = entries[0].get("ocr")
    if not isinstance(ocr, dict) or not (ocr.get("matches") is True or ocr.get("passed") is True):
        raise ValueError(f"{ratio} 封面未通过 OCR 验字")
    path = _entry_path(entries[0], episode_root)
    if not path.is_file():
        raise FileNotFoundError(f"{ratio} 封面不存在: {path}")
    return path


def _required_text(mapping: dict[str, Any], key: str, label: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"发布信息缺少{label}")
    return value.strip()


def _publish_info(manifest: Any, config: Any) -> dict[str, Any]:
    raw = manifest.raw.get("publish") or manifest.raw.get("publish_info")
    if not isinstance(raw, dict):
        raise ValueError("manifest 缺少 publish 发布信息")
    brand = config.raw["brand"]
    account_name = str(raw.get("account_name") or brand.get("account_name") or "").strip()
    intro = str(raw.get("intro") or brand.get("intro") or "").strip()
    if not account_name or not intro:
        raise ValueError("发布信息缺少账号名或简介")
    info = {
        "account_name": account_name,
        "intro": intro,
        "cover_text": _required_text(raw, "cover_text", "封面词"),
        "short_title": _required_text(raw, "short_title", "短标题"),
        "description": _required_text(raw, "description", "描述"),
        "hashtags": raw.get("hashtags"),
    }
    if len(info["short_title"]) > 16:
        raise ValueError("短标题不得超过 16 个字符")
    hashtags = info["hashtags"]
    if not isinstance(hashtags, list) or not 3 <= len(hashtags) <= 5:
        raise ValueError("话题必须是 3–5 个文本的列表")
    normalized = []
    for hashtag in hashtags:
        if not isinstance(hashtag, str) or not hashtag.strip():
            raise ValueError("话题不得包含空值")
        normalized.append(hashtag.strip().lstrip("#"))
    info["hashtags"] = normalized
    return info


def _render_publish_info(info: dict[str, Any]) -> str:
    hashtags = " ".join(f"#{item}" for item in info["hashtags"])
    return f"""# 发布信息

- 账号名：{info['account_name']}
- 账号简介：{info['intro']}
- 封面词：{info['cover_text']}
- 短标题：{info['short_title']}
- 描述：{info['description']}
- 话题：{hashtags}
"""


def build(manifest_path: Path, delivery_root: Path) -> Path:
    manifest = load_manifest(manifest_path)
    if manifest.raw["stage"] != "final_review":
        raise ValueError("仅 final_review 阶段可生成交付包")
    final_approval = manifest.raw["approvals"].get("final_review", {})
    if final_approval.get("status") != "approved":
        raise ValueError("final_review 尚未批准")
    qa = manifest.raw.get("qa")
    if not isinstance(qa, dict) or qa.get("passed") is not True:
        raise ValueError("成片 QA 尚未通过")

    project_root = _project_root(manifest_path)
    episode_root = manifest_path.parent.resolve()
    config = load_config(project_root / "config.yaml")
    _, final_video = _single_asset(manifest, {"final_video", "approved_video"}, episode_root, "最终成片")
    if final_video.suffix.lower() != ".mp4":
        raise ValueError("最终成片必须是 MP4，打包命令不会暗中转码")
    cover_3x4 = _cover(manifest, "3:4", episode_root)
    cover_4x3 = _cover(manifest, "4:3", episode_root)
    info = _publish_info(manifest, config)

    episode = manifest.raw["episode"]
    safe_title = SAFE_TITLE.sub("-", str(episode["title"])).strip("-_")
    if not safe_title:
        raise ValueError("期目标题无法生成安全交付目录名")
    root = delivery_root.expanduser().resolve()
    if root in {Path(root.anchor), Path.home().resolve(), project_root}:
        raise ValueError("交付根目录不得是系统根目录、用户主目录或项目根目录")
    target = root / f"{int(episode['number']):03d}-{safe_title}"
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise FileExistsError(f"拒绝覆盖非空交付目录: {target}")

    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(final_video, target / "视频.mp4")
    with Image.open(cover_3x4) as image:
        image.save(target / "封面-3x4.png", format="PNG")
    with Image.open(cover_4x3) as image:
        image.save(target / "封面-4x3.png", format="PNG")
    (target / "发布信息.md").write_text(_render_publish_info(info), encoding="utf-8")

    manifest.raw["delivery"] = {"status": "ready", "directory": str(target)}
    transition(manifest, "delivery_ready", "package_delivery.py", "final_review 已批准，QA 通过，交付包已复制")
    save_manifest(manifest_path, manifest)
    return target


def _intersects(candidate: Path, protected: Path) -> bool:
    try:
        candidate.relative_to(protected)
        return True
    except ValueError:
        pass
    try:
        protected.relative_to(candidate)
        return True
    except ValueError:
        return False


def _size(path: Path) -> int:
    if path.is_symlink():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for child in path.rglob("*"):
        if child.is_file() and not child.is_symlink():
            total += child.stat().st_size
    return total


def cleanup_candidates(manifest_path: Path) -> list[dict[str, Any]]:
    manifest = load_manifest(manifest_path)
    project_root = _project_root(manifest_path)
    episode_root = manifest_path.parent.resolve()
    protected = {manifest_path.resolve(), (project_root / "delivery").resolve()}
    delivery = manifest.raw.get("delivery", {})
    if isinstance(delivery, dict) and isinstance(delivery.get("directory"), str) and delivery["directory"].strip():
        protected.add(Path(delivery["directory"]).expanduser().resolve())
    candidates: set[Path] = set()
    for entry in manifest.raw.get("assets", []):
        if not isinstance(entry, dict):
            continue
        path = _entry_path(entry, episode_root)
        if _is_approved(entry):
            protected.add(path)
        if str(entry.get("status", "")).strip().lower() in CLEANUP_STATUSES:
            candidates.add(path)
    temporary_root = episode_root / "tmp"
    if temporary_root.is_dir():
        candidates.update(path.resolve() for path in temporary_root.iterdir())

    results = []
    for candidate in sorted(candidates, key=str):
        if candidate.is_symlink() or not candidate.exists():
            continue
        try:
            candidate.relative_to(project_root)
        except ValueError:
            continue
        if "approved" in candidate.parts:
            continue
        if any(_intersects(candidate, item) for item in protected):
            continue
        results.append({"path": str(candidate), "bytes": _size(candidate)})
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="生成交付包或只读清理候选清单")
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build")
    build_parser.add_argument("--manifest", required=True)
    build_parser.add_argument("--delivery-root", required=True)
    cleanup_parser = commands.add_parser("cleanup-list")
    cleanup_parser.add_argument("--manifest", required=True)
    args = parser.parse_args()
    try:
        manifest_path = Path(args.manifest).expanduser().resolve()
        if args.command == "build":
            print(build(manifest_path, Path(args.delivery_root)))
        else:
            payload = {"deleted": False, "candidates": cleanup_candidates(manifest_path)}
            print(json.dumps(payload, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as error:
        parser.exit(2, f"错误: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
