#!/usr/bin/env python3
"""Run exactly one guarded provider operation and atomically record its result."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from daoist_factory import TaskRecord, append_task, load_config, load_manifest, save_manifest
from daoist_factory.guards import GuardError, assert_generation_allowed
from daoist_factory.providers import get_provider
from daoist_factory.providers.base import (
    AsrRequest,
    ImageRequest,
    SpeechRequest,
    VideoRequest,
    VisionRequest,
)


SAFE_SHOT = re.compile(r"^[0-9A-Za-z\u4e00-\u9fff_-]+$")


def _project_root(manifest_path: Path) -> Path:
    for parent in (manifest_path.parent, *manifest_path.parents):
        if (parent / "config.yaml").is_file():
            return parent.resolve()
    raise FileNotFoundError("无法从 manifest 定位项目 config.yaml")


def _text_file(raw_path: str, label: str) -> str:
    path = Path(raw_path).expanduser().resolve()
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{label}文件不得为空: {path}")
    return text


def _shot_name(value: str) -> str:
    normalized = value.strip()
    if not normalized or not SAFE_SHOT.fullmatch(normalized):
        raise ValueError("SHOT 只能包含字母、数字、汉字、短横线和下划线")
    return normalized


def _provider_settings(config: Any, provider_name: str) -> dict[str, Any]:
    key = provider_name.replace("-", "_")
    value = config.raw.get("provider_settings", {}).get(key, {})
    return value if isinstance(value, dict) else {}


def _configured_estimate(
    config: Any,
    provider_name: str,
    kind: str,
    request: object,
) -> float | None:
    settings = _provider_settings(config, provider_name)
    pricing = settings.get("pricing", {})
    if not isinstance(pricing, dict):
        pricing = {}
    direct = pricing.get("estimated_cost", settings.get("estimated_cost"))
    if isinstance(direct, (int, float)) and not isinstance(direct, bool) and direct >= 0:
        return float(direct)
    if kind == "image":
        unit = pricing.get("per_image")
        count = getattr(request, "count", 1)
        if isinstance(unit, (int, float)) and not isinstance(unit, bool):
            return float(unit) * int(count)
    if kind == "video":
        unit = pricing.get("per_second")
        duration = getattr(request, "duration_seconds", None)
        if isinstance(unit, (int, float)) and not isinstance(unit, bool) and duration is not None:
            return float(unit) * float(duration)
    if kind == "speech":
        unit = pricing.get("per_character")
        text = getattr(request, "text", "")
        if isinstance(unit, (int, float)) and not isinstance(unit, bool):
            return float(unit) * len(text)
    return None


def _planned_estimate(
    explicit: float | None,
    provider: Any,
    config: Any,
    provider_name: str,
    kind: str,
    request: object,
) -> float | None:
    if explicit is not None:
        if explicit < 0:
            raise ValueError("--estimated-cost 不得为负数")
        return explicit
    quantity = getattr(request, "count", None)
    if quantity is None and kind == "speech":
        quantity = len(getattr(request, "text", ""))
    provider_estimate = provider.estimated_cost(
        quantity=int(quantity or 1),
        duration_seconds=float(getattr(request, "duration_seconds", 0) or 0),
    )
    if provider_estimate is not None:
        return float(provider_estimate)
    return _configured_estimate(config, provider_name, kind, request)


def _ensure_output_available(request: object) -> None:
    output_path = getattr(request, "output_path", None)
    if isinstance(output_path, Path) and output_path.exists():
        raise FileExistsError(f"拒绝覆盖已有输出: {output_path}")
    output_dir = getattr(request, "output_dir", None)
    if isinstance(output_dir, Path) and output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError(f"拒绝写入非空生成目录: {output_dir}")


def _operation(args: argparse.Namespace, project_root: Path, config: Any) -> tuple[str, str, object, str]:
    episode_root = Path(args.manifest).expanduser().resolve().parent
    spec = config.raw["video"]["output_spec"]
    if args.command == "image":
        prompt = _text_file(args.prompt_file, "Prompt")
        if args.purpose == "shot":
            if not args.shot:
                raise ValueError("image --purpose shot 必须提供 --shot")
            shot = _shot_name(args.shot)
            output_dir = episode_root / "images" / "generated" / shot
            ratio = config.raw["video"]["aspect_ratio"]
            gate = "storyboard_review"
        else:
            if args.aspect_ratio not in {"3:4", "4:3"}:
                raise ValueError("image --purpose cover 只支持 --aspect-ratio 3:4 或 4:3")
            output_dir = episode_root / "images" / "generated" / "covers" / args.aspect_ratio.replace(":", "x")
            ratio = args.aspect_ratio
            gate = "cover_generation"
        request = ImageRequest(
            project_root=project_root,
            prompt=prompt,
            output_dir=output_dir.resolve(),
            aspect_ratio=ratio,
            resolution=None,
            count=1,
        )
        return "image", config.raw["providers"]["image"], request, gate
    if args.command == "video":
        shot = _shot_name(args.shot)
        image = Path(args.image).expanduser().resolve()
        if not image.is_file():
            raise FileNotFoundError(f"源图不存在: {image}")
        request = VideoRequest(
            project_root=project_root,
            prompt=_text_file(args.prompt_file, "Prompt"),
            image=image,
            output_path=(episode_root / "video" / "shots" / f"{shot}.mp4").resolve(),
            aspect_ratio=config.raw["video"]["aspect_ratio"],
            resolution=config.raw["video"]["resolution"],
            duration_seconds=float(config.raw["video"].get("shot_duration_seconds", 5)),
        )
        return "video", config.raw["providers"]["video"], request, "voice_review"
    if args.command == "speech":
        audio = config.raw["audio"]
        voice_id = str(audio.get("voice_id", "")).strip()
        if not voice_id:
            raise ValueError("config.audio.voice_id 未配置")
        request = SpeechRequest(
            project_root=project_root,
            text=_text_file(args.text_file, "旁白文字"),
            output_path=(episode_root / "audio" / "narration.mp3").resolve(),
            voice_id=voice_id,
            rate=float(audio.get("rate", 1.0)),
            pitch=float(audio.get("pitch", 1.0)),
            volume=int(audio.get("volume", 60)),
        )
        return "speech", config.raw["providers"]["speech"], request, "images_review"
    if args.command == "asr":
        audio_path = Path(args.audio).expanduser().resolve()
        if not audio_path.is_file():
            raise FileNotFoundError(f"音频不存在: {audio_path}")
        request = AsrRequest(
            project_root=project_root,
            audio_path=audio_path,
            output_path=(episode_root / "audio" / "asr.json").resolve(),
        )
        return "asr", config.raw["providers"]["asr"], request, "images_review"
    image_path = Path(args.image).expanduser().resolve()
    if not image_path.is_file():
        raise FileNotFoundError(f"图片不存在: {image_path}")
    request = VisionRequest(
        project_root=project_root,
        image_path=image_path,
        question=_text_file(args.question_file, "视觉检查问题"),
        output_path=(episode_root / "qa" / f"vision-{image_path.stem}.json").resolve(),
    )
    return "vision", config.raw["providers"]["vision"], request, "storyboard_review"


def _execute(provider: Any, kind: str, request: object) -> Any:
    if kind in {"image", "video"}:
        return provider.generate(request)
    if kind == "speech":
        return provider.synthesize(request)
    if kind == "asr":
        return provider.transcribe(request)
    return provider.inspect(request)


def _record_outputs(
    manifest: Any,
    args: argparse.Namespace,
    kind: str,
    request: object,
    output_paths: tuple[Path, ...],
) -> None:
    for path in output_paths:
        record: dict[str, Any] = {
            "kind": kind,
            "path": str(path),
            "status": "generated",
        }
        if kind == "image" and args.purpose == "shot":
            record.update({"kind": "image_shot", "shot": args.shot})
        elif kind == "image":
            record.update({"kind": "cover", "aspect_ratio": args.aspect_ratio})
        elif kind == "video":
            record.update(
                {
                    "kind": "video_shot",
                    "shot": args.shot,
                    "duration_seconds": getattr(request, "duration_seconds", None),
                }
            )
        elif kind == "speech":
            record["kind"] = "narration"
        elif kind == "asr":
            record["kind"] = "asr"
        elif kind == "vision":
            record["kind"] = "vision_report"
        manifest.raw["assets"].append(record)


def run(args: argparse.Namespace) -> dict[str, Any]:
    manifest_path = Path(args.manifest).expanduser().resolve()
    manifest = load_manifest(manifest_path)
    project_root = _project_root(manifest_path)
    config = load_config(project_root / "config.yaml")
    kind, provider_name, request, gate = _operation(args, project_root, config)
    _ensure_output_available(request)
    provider = get_provider(provider_name, config)
    estimate = _planned_estimate(args.estimated_cost, provider, config, provider_name, kind, request)
    plan = {
        "provider": provider_name,
        "kind": kind,
        "gate": gate,
        "estimated_cost": estimate if estimate is not None else "unknown",
        "currency": manifest.raw["budget"]["currency"],
    }
    print(json.dumps(plan, ensure_ascii=False), file=sys.stderr)
    assert_generation_allowed(manifest, gate, provider.capabilities(), request, estimate)
    try:
        result = _execute(provider, kind, request)
    except Exception as error:
        append_task(
            manifest,
            TaskRecord(
                provider=provider_name,
                kind=kind,
                task_id=None,
                status="failed",
                estimated_cost=estimate,
                actual_cost=None,
                outputs=(),
                error=type(error).__name__,
            ),
        )
        save_manifest(manifest_path, manifest)
        raise RuntimeError("供应商调用失败，已记录一次失败且不会重试") from error
    record = TaskRecord(
        provider=provider_name,
        kind=kind,
        task_id=result.task_id,
        status=result.status,
        estimated_cost=estimate if result.estimated_cost is None else result.estimated_cost,
        actual_cost=result.actual_cost,
        outputs=tuple(str(path) for path in result.output_paths),
        error=(
            str(result.response_summary.get("error") or result.response_summary.get("error_code"))
            if result.status == "failed"
            and (result.response_summary.get("error") or result.response_summary.get("error_code"))
            else None
        ),
    )
    append_task(manifest, record)
    _record_outputs(manifest, args, kind, request, result.output_paths)
    reserved = result.actual_cost
    if reserved is None and result.status in {"submitted", "running", "succeeded"}:
        reserved = estimate
    if reserved is not None:
        manifest.raw["budget"]["spent"] = float(manifest.raw["budget"].get("spent", 0)) + float(reserved)
    save_manifest(manifest_path, manifest)
    return {
        "task_id": result.task_id,
        "status": result.status,
        "outputs": [str(path) for path in result.output_paths],
        "estimated_cost": record.estimated_cost,
        "actual_cost": record.actual_cost,
    }


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--manifest", required=True)
    parser.add_argument(
        "--estimated-cost",
        type=float,
        help="已向用户展示并获得当前批准的本次预计费用；已配置 pricing 时可省略",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="发起一次受审核和预算护栏保护的供应商调用")
    commands = parser.add_subparsers(dest="command", required=True)

    image_parser = commands.add_parser("image")
    _add_common(image_parser)
    image_parser.add_argument("--purpose", required=True, choices=("shot", "cover"))
    image_parser.add_argument("--shot")
    image_parser.add_argument("--aspect-ratio")
    image_parser.add_argument("--prompt-file", required=True)

    video_parser = commands.add_parser("video")
    _add_common(video_parser)
    video_parser.add_argument("--shot", required=True)
    video_parser.add_argument("--image", required=True)
    video_parser.add_argument("--prompt-file", required=True)

    speech_parser = commands.add_parser("speech")
    _add_common(speech_parser)
    speech_parser.add_argument("--text-file", required=True)

    asr_parser = commands.add_parser("asr")
    _add_common(asr_parser)
    asr_parser.add_argument("--audio", required=True)

    vision_parser = commands.add_parser("vision")
    _add_common(vision_parser)
    vision_parser.add_argument("--image", required=True)
    vision_parser.add_argument("--question-file", required=True)

    args = parser.parse_args()
    try:
        payload = run(args)
    except (OSError, ValueError, RuntimeError, GuardError) as error:
        parser.exit(2, f"错误: {error}\n")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
