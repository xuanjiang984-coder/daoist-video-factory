#!/usr/bin/env python3
"""Compose approved episode assets with ffmpeg without invoking a shell."""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from daoist_factory import load_config, load_manifest, save_manifest


APPROVED_STATUSES = {"approved", "accepted", "final"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def _project_root(manifest_path: Path) -> Path:
    for parent in (manifest_path.parent, *manifest_path.parents):
        if (parent / "config.yaml").is_file():
            return parent.resolve()
    raise FileNotFoundError("无法从 manifest 定位项目 config.yaml")


def _entry_kind(entry: dict[str, Any]) -> str:
    return str(entry.get("kind") or entry.get("type") or entry.get("role") or "").strip().lower()


def _is_approved(entry: dict[str, Any]) -> bool:
    status = str(entry.get("status", "")).strip().lower()
    if status in APPROVED_STATUSES or entry.get("approved") is True:
        return True
    review = entry.get("human_review")
    return isinstance(review, dict) and str(review.get("status", "")).lower() == "approved"


def _entry_path(entry: dict[str, Any], episode_root: Path) -> Path:
    raw = entry.get("path") or entry.get("file") or entry.get("output")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("资产记录缺少 path")
    path = Path(raw).expanduser()
    return (path if path.is_absolute() else episode_root / path).resolve()


def _approved_assets(manifest: Any, kinds: set[str]) -> list[dict[str, Any]]:
    assets = manifest.raw.get("assets", [])
    return [
        entry
        for entry in assets
        if isinstance(entry, dict) and _entry_kind(entry) in kinds and _is_approved(entry)
    ]


def _shot_number(entry: dict[str, Any]) -> int:
    value = entry.get("shot") or entry.get("shot_number") or entry.get("index")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value)
    return 9999


def _escape_filter_path(path: Path) -> str:
    return str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _escape_drawtext(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("'", "\\'")
        .replace(":", "\\:")
        .replace("%", "\\%")
    )


def _run(command: list[str]) -> None:
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        detail = completed.stderr.strip().splitlines()[-1] if completed.stderr.strip() else "未知错误"
        raise RuntimeError(f"多媒体命令失败: {detail}")


def _duration(path: Path) -> float:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        raise RuntimeError(f"无法读取媒体时长: {path}")
    payload = json.loads(completed.stdout)
    try:
        return float(payload["format"]["duration"])
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"媒体时长缺失: {path}") from error


def _prepare_shot(
    source: Path,
    destination: Path,
    duration: float,
    width: int,
    height: int,
    fps: int,
) -> None:
    suffix = source.suffix.lower()
    common_output = [
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-t",
        f"{duration:.3f}",
        str(destination),
    ]
    if suffix in IMAGE_SUFFIXES:
        frames = max(1, round(duration * fps))
        zoompan = (
            f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,"
            f"crop={width * 2}:{height * 2},"
            f"zoompan=z='min(1.0+0.004*on,1.25)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={width}x{height}:fps={fps},format=yuv420p"
        )
        _run(["ffmpeg", "-y", "-loop", "1", "-i", str(source), "-vf", zoompan, *common_output])
        return
    if suffix not in VIDEO_SUFFIXES:
        raise ValueError(f"不支持的镜头文件类型: {source.suffix}")
    video_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},fps={fps},format=yuv420p"
    )
    _run(["ffmpeg", "-y", "-i", str(source), "-vf", video_filter, *common_output])


def _find_single_approved(manifest: Any, kinds: set[str], label: str, episode_root: Path) -> Path:
    entries = _approved_assets(manifest, kinds)
    if len(entries) != 1:
        raise ValueError(f"需要且只能有一个已批准{label}资产，当前为 {len(entries)} 个")
    path = _entry_path(entries[0], episode_root)
    if not path.is_file():
        raise FileNotFoundError(f"{label}文件不存在: {path}")
    return path


def _find_subtitles(manifest: Any, episode_root: Path) -> Path:
    entries = [
        entry
        for entry in manifest.raw.get("assets", [])
        if isinstance(entry, dict)
        and _entry_kind(entry) in {"subtitles", "subtitle", "ass"}
        and str(entry.get("status", "")).lower() not in {"failed", "rejected", "superseded"}
    ]
    if len(entries) == 1:
        path = _entry_path(entries[0], episode_root)
        if path.is_file():
            return path
    discovered = sorted((episode_root / "subtitles").glob("*.ass"))
    if len(discovered) != 1:
        raise ValueError("需要且只能定位一个由真实 ASR 时间戳生成的 ASS 字幕")
    return discovered[0].resolve()


def compose(manifest_path: Path, output_path: Path) -> Path:
    manifest = load_manifest(manifest_path)
    project_root = _project_root(manifest_path)
    episode_root = manifest_path.parent.resolve()
    config = load_config(project_root / "config.yaml")
    shots = sorted(
        _approved_assets(manifest, {"video_shot", "shot_video", "shot"}),
        key=_shot_number,
    )
    expected_shots = int(config.raw["video"]["shot_count"])
    if len(shots) != expected_shots:
        raise ValueError(f"已批准镜头数量应为 {expected_shots}，当前为 {len(shots)}")
    shot_paths = [_entry_path(entry, episode_root) for entry in shots]
    missing = [str(path) for path in shot_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError("镜头文件不存在: " + ", ".join(missing))

    narration = _find_single_approved(
        manifest,
        {"narration", "voice", "speech"},
        "旁白",
        episode_root,
    )
    subtitles = _find_subtitles(manifest, episode_root)

    raw_bgm = config.raw["audio"].get("bgm_path")
    if not isinstance(raw_bgm, str) or not raw_bgm.strip():
        raise ValueError("config.audio.bgm_path 未配置")
    bgm_candidate = Path(raw_bgm).expanduser()
    bgm = (bgm_candidate if bgm_candidate.is_absolute() else project_root / bgm_candidate).resolve()
    if not bgm.is_file():
        raise FileNotFoundError(f"BGM 不存在: {bgm}")
    try:
        bgm.relative_to(project_root)
    except ValueError:
        if config.raw["audio"].get("allow_external_bgm") is not True:
            raise ValueError("项目外 BGM 必须通过 config.audio.allow_external_bgm=true 明确配置")

    resolved_output = output_path if output_path.is_absolute() else episode_root / output_path
    resolved_output = resolved_output.resolve()
    approved_paths = {
        _entry_path(entry, episode_root)
        for entry in manifest.raw.get("assets", [])
        if isinstance(entry, dict) and _is_approved(entry)
    }
    if resolved_output in approved_paths:
        raise ValueError("拒绝覆盖 approved 资产")
    resolved_output.parent.mkdir(parents=True, exist_ok=True)

    spec = manifest.raw["approved_output_spec"]
    width, height, fps = int(spec["width"]), int(spec["height"]), int(spec["fps"])
    total_duration = float(spec["target_duration_seconds"])
    durations = []
    default_duration = total_duration / len(shots)
    for entry in shots:
        value = entry.get("duration_seconds", default_duration)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise ValueError("镜头 duration_seconds 必须为正数")
        durations.append(float(value))
    narration_duration = _duration(narration)
    if narration_duration > sum(durations):
        raise ValueError("旁白时长超过镜头总时长，拒绝生成画面提前结束的成片")

    brand = config.raw["brand"]
    seal_text = str(brand.get("seal_text", "")).strip()
    disclaimer = str(brand.get("disclaimer", "")).strip()
    if not seal_text or not disclaimer:
        raise ValueError("合成前必须配置 brand.seal_text 和 brand.disclaimer")
    subtitle_config = config.raw.get("subtitle", {})
    font_path = str(subtitle_config.get("font_path", "")).strip() if isinstance(subtitle_config, dict) else ""

    with tempfile.TemporaryDirectory(prefix="daoist-compose-") as temporary:
        temp_root = Path(temporary)
        prepared = []
        for index, (source, duration) in enumerate(zip(shot_paths, durations), start=1):
            destination = temp_root / f"shot-{index:03d}.mp4"
            _prepare_shot(source, destination, duration, width, height, fps)
            prepared.append(destination)
        concat_list = temp_root / "shots.txt"
        concat_list.write_text(
            "".join(f"file '{str(path).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'\n" for path in prepared),
            encoding="utf-8",
        )
        joined = temp_root / "joined.mp4"
        _run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c",
                "copy",
                str(joined),
            ]
        )

        filters = [f"subtitles=filename='{_escape_filter_path(subtitles)}'"]
        if font_path:
            font = Path(font_path).expanduser()
            font = (font if font.is_absolute() else project_root / font).resolve()
            filters[0] += f":fontsdir='{_escape_filter_path(font.parent)}'"
        filters.extend(
            [
                f"drawtext=text='{_escape_drawtext(seal_text)}':x=40:y=40:fontsize={max(24, height // 22)}:fontcolor=0xC83232:borderw=2:bordercolor=0x6E1414",
                f"drawtext=text='{_escape_drawtext(disclaimer)}':x=w-tw-36:y=32:fontsize={max(18, height // 36)}:fontcolor=white@0.75:borderw=1:bordercolor=black@0.6",
            ]
        )
        bgm_volume = float(config.raw["audio"]["bgm_volume"])
        filter_complex = (
            f"[0:v]{','.join(filters)}[v];"
            f"[1:a]aresample=48000,volume=1.0[n];"
            f"[2:a]aresample=48000,volume={bgm_volume}[b];"
            "[n][b]amix=inputs=2:duration=longest:dropout_transition=0[a]"
        )
        _run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(joined),
                "-i",
                str(narration),
                "-stream_loop",
                "-1",
                "-i",
                str(bgm),
                "-filter_complex",
                filter_complex,
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-r",
                str(fps),
                "-c:a",
                "aac",
                "-t",
                f"{sum(durations):.3f}",
                str(resolved_output),
            ]
        )

    manifest.raw["assets"].append(
        {
            "kind": "draft_video",
            "path": str(resolved_output),
            "status": "draft",
            "source": "compose_video.py",
        }
    )
    save_manifest(manifest_path, manifest)
    return resolved_output


def main() -> int:
    parser = argparse.ArgumentParser(description="合成已批准镜头、旁白、字幕与 BGM")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        output = compose(
            Path(args.manifest).expanduser().resolve(),
            Path(args.output).expanduser(),
        )
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        parser.exit(2, f"错误: {error}\n")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
