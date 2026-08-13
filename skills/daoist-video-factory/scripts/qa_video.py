#!/usr/bin/env python3
"""Run local specification and freeze checks and merge required QA evidence."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

from daoist_factory import load_config, load_manifest, save_manifest


MOVING_MARKERS = {"zoom", "zoom_in", "push_in", "pan", "camera_move", "推近", "运镜", "移镜"}
APPROVED_STATUSES = {"approved", "accepted", "final"}


def _project_root(manifest_path: Path) -> Path:
    for parent in (manifest_path.parent, *manifest_path.parents):
        if (parent / "config.yaml").is_file():
            return parent.resolve()
    raise FileNotFoundError("无法从 manifest 定位项目 config.yaml")


def _probe(path: Path) -> dict[str, Any]:
    completed = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip().splitlines()[-1] if completed.stderr.strip() else "未知错误"
        raise RuntimeError(f"ffprobe 失败: {detail}")
    payload = json.loads(completed.stdout)
    if not isinstance(payload, dict):
        raise ValueError("ffprobe 返回格式无效")
    return payload


def _fps(value: Any) -> float | None:
    if not isinstance(value, str) or value in {"", "0/0"}:
        return None
    try:
        return float(Fraction(value))
    except (ValueError, ZeroDivisionError):
        return None


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _actual_spec(payload: dict[str, Any]) -> dict[str, Any]:
    streams = payload.get("streams", [])
    if not isinstance(streams, list):
        streams = []
    videos = [stream for stream in streams if isinstance(stream, dict) and stream.get("codec_type") == "video"]
    audios = [stream for stream in streams if isinstance(stream, dict) and stream.get("codec_type") == "audio"]
    video = videos[0] if videos else {}
    audio = audios[0] if audios else {}
    format_data = payload.get("format", {}) if isinstance(payload.get("format"), dict) else {}
    width, height = video.get("width"), video.get("height")
    return {
        "width": width,
        "height": height,
        "aspect_ratio": f"{width}:{height}" if isinstance(width, int) and isinstance(height, int) else None,
        "duration_seconds": _number(format_data.get("duration")),
        "fps": _fps(video.get("avg_frame_rate") or video.get("r_frame_rate")),
        "bitrate": int(format_data["bit_rate"]) if str(format_data.get("bit_rate", "")).isdigit() else None,
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "audio_track_count": len(audios),
    }


def _ratio_matches(expected: str, width: Any, height: Any) -> bool:
    try:
        left, right = (float(part) for part in expected.split(":", 1))
        return math.isclose(float(width) / float(height), left / right, rel_tol=0.002, abs_tol=0.002)
    except (AttributeError, TypeError, ValueError, ZeroDivisionError):
        return False


def _spec_report(expected: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    duration = actual["duration_seconds"]
    target = float(expected["target_duration_seconds"])
    tolerance = float(expected["allowed_duration_deviation_seconds"])
    checks = {
        "width": actual["width"] == expected["width"],
        "height": actual["height"] == expected["height"],
        "aspect_ratio": _ratio_matches(expected["aspect_ratio"], actual["width"], actual["height"]),
        "duration": duration is not None and abs(duration - target) <= tolerance,
        "fps": actual["fps"] is not None and math.isclose(actual["fps"], float(expected["fps"]), abs_tol=0.02),
        "video_codec": actual["video_codec"] == expected["video_codec"],
        "audio_codec": actual["audio_codec"] == expected["audio_codec"],
        "audio_track_count": actual["audio_track_count"] == expected["audio_track_count"],
    }
    if "bitrate" in expected:
        checks["bitrate"] = actual["bitrate"] == expected["bitrate"]
    return {"expected": expected, "actual": actual, "checks": checks, "passed": all(checks.values())}


def _entry_kind(entry: dict[str, Any]) -> str:
    return str(entry.get("kind") or entry.get("type") or entry.get("role") or "").strip().lower()


def _is_approved(entry: dict[str, Any]) -> bool:
    if str(entry.get("status", "")).lower() in APPROVED_STATUSES or entry.get("approved") is True:
        return True
    review = entry.get("human_review")
    return isinstance(review, dict) and str(review.get("status", "")).lower() == "approved"


def _entry_path(entry: dict[str, Any], episode_root: Path) -> Path:
    raw = entry.get("path") or entry.get("file") or entry.get("output")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("资产记录缺少 path")
    path = Path(raw).expanduser()
    return (path if path.is_absolute() else episode_root / path).resolve()


def _shot_number(entry: dict[str, Any]) -> int:
    value = entry.get("shot") or entry.get("shot_number") or entry.get("index")
    try:
        return int(value)
    except (TypeError, ValueError):
        return 9999


def _frame(video: Path, time_seconds: float, output: Path) -> None:
    completed = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{time_seconds:.3f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-y",
            str(output),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0 or not output.is_file():
        raise RuntimeError(f"无法抽取 {time_seconds:.3f}s 画面")


def _mean_absolute_difference(first: Path, second: Path) -> float:
    with Image.open(first) as first_image, Image.open(second) as second_image:
        left = first_image.convert("RGB")
        right = second_image.convert("RGB")
        if left.size != right.size:
            raise ValueError("定格检测的两帧尺寸不一致")
        return sum(ImageStat.Stat(ImageChops.difference(left, right)).mean) / 3.0


def _freeze_report(manifest: Any, video: Path, threshold: float) -> dict[str, Any]:
    assets = manifest.raw.get("assets", [])
    shots = sorted(
        [
            entry
            for entry in assets
            if isinstance(entry, dict)
            and _entry_kind(entry) in {"video_shot", "shot_video", "shot"}
            and _is_approved(entry)
        ],
        key=_shot_number,
    )
    default_duration = float(manifest.raw["approved_output_spec"]["target_duration_seconds"]) / max(len(shots), 1)
    elapsed = 0.0
    results = []
    with tempfile.TemporaryDirectory(prefix="daoist-freeze-") as temporary:
        temp_root = Path(temporary)
        for index, shot in enumerate(shots, start=1):
            motion = str(shot.get("motion") or shot.get("camera_motion") or "").strip().lower()
            duration = float(shot.get("duration_seconds", default_duration))
            moving = any(marker in motion for marker in MOVING_MARKERS)
            result: dict[str, Any] = {
                "shot": _shot_number(shot) if _shot_number(shot) != 9999 else index,
                "start_seconds": elapsed,
                "motion": motion,
                "required": moving,
            }
            if moving:
                first = temp_root / f"{index}-a.png"
                second = temp_root / f"{index}-b.png"
                _frame(video, elapsed + min(0.05, duration / 10), first)
                _frame(video, elapsed + min(0.55, max(duration - 0.01, 0.06)), second)
                difference = _mean_absolute_difference(first, second)
                result.update({"mean_absolute_difference": difference, "threshold": threshold, "passed": difference >= threshold})
            else:
                result.update({"passed": True, "skipped": "未标记为推近或运镜"})
            results.append(result)
            elapsed += duration
    return {
        "threshold": threshold,
        "shots": results,
        "passed": bool(results) and all(item["passed"] for item in results),
    }


def _single_asset(manifest: Any, kinds: set[str], episode_root: Path) -> Path:
    entries = [
        entry
        for entry in manifest.raw.get("assets", [])
        if isinstance(entry, dict) and _entry_kind(entry) in kinds and _is_approved(entry)
    ]
    if len(entries) != 1:
        raise ValueError("无法唯一定位已批准旁白")
    path = _entry_path(entries[0], episode_root)
    if not path.is_file():
        raise FileNotFoundError(f"旁白不存在: {path}")
    return path


def _evidence(value: Any, label: str) -> dict[str, Any]:
    if isinstance(value, dict) and isinstance(value.get("passed"), bool):
        return value
    return {"passed": False, "reason": f"缺少已配置适配器产生的{label}结果"}


def qa(manifest_path: Path, video: Path, report_path: Path) -> Path:
    manifest = load_manifest(manifest_path)
    project_root = _project_root(manifest_path)
    episode_root = manifest_path.parent.resolve()
    config = load_config(project_root / "config.yaml")
    if not video.is_file():
        raise FileNotFoundError(f"成片不存在: {video}")
    actual = _actual_spec(_probe(video))
    spec = _spec_report(manifest.raw["approved_output_spec"], actual)
    threshold = float(config.raw.get("qa", {}).get("freeze_threshold", 5)) if isinstance(config.raw.get("qa", {}), dict) else 5.0
    freeze = _freeze_report(manifest, video, threshold)
    narration = _single_asset(manifest, {"narration", "voice", "speech"}, episode_root)
    narration_actual = _actual_spec(_probe(narration))["duration_seconds"]
    narration_check = {
        "narration_seconds": narration_actual,
        "video_seconds": actual["duration_seconds"],
        "passed": narration_actual is not None
        and actual["duration_seconds"] is not None
        and narration_actual <= actual["duration_seconds"],
    }
    previous_qa = manifest.raw.get("qa", {})
    ocr = _evidence(previous_qa.get("ocr") if isinstance(previous_qa, dict) else None, "OCR")
    bgm_evidence = _evidence(previous_qa.get("bgm") if isinstance(previous_qa, dict) else None, "BGM 音量抽查")
    bgm_path = Path(str(config.raw["audio"].get("bgm_path", ""))).expanduser()
    if not bgm_path.is_absolute():
        bgm_path = project_root / bgm_path
    bgm = {
        **bgm_evidence,
        "configured_path": str(bgm_path.resolve()),
        "configured_volume": config.raw["audio"].get("bgm_volume"),
        "file_exists": bgm_path.is_file(),
    }
    bgm["passed"] = bool(bgm_evidence.get("passed")) and bgm["file_exists"]
    report = {
        "spec": spec,
        "freeze_detection": freeze,
        "ocr": ocr,
        "narration_duration": narration_check,
        "bgm": bgm,
        "passed": all(
            item.get("passed") is True
            for item in (spec, freeze, ocr, narration_check, bgm)
        ),
    }
    resolved_report = report_path if report_path.is_absolute() else episode_root / report_path
    resolved_report = resolved_report.resolve()
    resolved_report.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=resolved_report.parent, delete=False, prefix=f".{resolved_report.name}.", suffix=".tmp"
    ) as temporary:
        temporary_path = Path(temporary.name)
        json.dump(report, temporary, ensure_ascii=False, indent=2)
        temporary.write("\n")
    temporary_path.replace(resolved_report)
    manifest.raw["qa"] = report
    save_manifest(manifest_path, manifest)
    return resolved_report


def main() -> int:
    parser = argparse.ArgumentParser(description="执行成片规格、定格、OCR、旁白与 BGM QA")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--video", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    try:
        output = qa(
            Path(args.manifest).expanduser().resolve(),
            Path(args.video).expanduser().resolve(),
            Path(args.report).expanduser(),
        )
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as error:
        parser.exit(2, f"错误: {error}\n")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
