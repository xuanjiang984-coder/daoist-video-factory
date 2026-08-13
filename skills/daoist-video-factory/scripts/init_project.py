#!/usr/bin/env python3
"""Create a user project from the bundled, credential-free template."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import yaml


SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_ROOT = SKILL_ROOT / "assets" / "project-template"


def _required_text(value: str, field_name: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{field_name}不得为空")
    return normalized


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _validate_target(raw_path: str) -> Path:
    target = Path(raw_path).expanduser().resolve()
    home = Path.home().resolve()
    if target in {Path(target.anchor), home, SKILL_ROOT}:
        raise ValueError("拒绝将项目初始化到根目录、用户主目录或 Skill 安装目录")
    if _is_relative_to(target, SKILL_ROOT):
        raise ValueError("拒绝将项目初始化到 Skill 安装目录内")
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise ValueError(f"目标已存在且非空: {target}")
    return target


def initialize(project_dir: str, account_name: str, seal_text: str) -> Path:
    target = _validate_target(project_dir)
    account = _required_text(account_name, "账号名")
    seal = _required_text(seal_text, "印章文字")
    if not TEMPLATE_ROOT.is_dir():
        raise FileNotFoundError(f"项目模板不存在: {TEMPLATE_ROOT}")

    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(TEMPLATE_ROOT, target, dirs_exist_ok=True)

    config_path = target / "config.yaml"
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("模板 config.yaml 顶层必须是映射")
    raw.setdefault("project", {})["name"] = account
    raw.setdefault("brand", {})["account_name"] = account
    raw["brand"]["seal_text"] = seal
    config_path.write_text(
        yaml.safe_dump(raw, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    (target / "episodes").mkdir(exist_ok=True)
    (target / "delivery").mkdir(exist_ok=True)
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化黑金道家视频项目")
    parser.add_argument("--project-dir", required=True)
    parser.add_argument("--account-name", required=True)
    parser.add_argument("--seal-text", required=True)
    args = parser.parse_args()
    try:
        target = initialize(args.project_dir, args.account_name, args.seal_text)
    except (OSError, ValueError, yaml.YAMLError) as error:
        parser.exit(2, f"错误: {error}\n")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
