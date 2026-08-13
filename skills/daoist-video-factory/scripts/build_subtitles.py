#!/usr/bin/env python3
"""Convert genuine sentence or word timestamps into UTF-8 ASS subtitles."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterable

from daoist_factory import load_config, load_manifest, save_manifest


def _project_root(manifest_path: Path) -> Path:
    for parent in (manifest_path.parent, *manifest_path.parents):
        if (parent / "config.yaml").is_file():
            return parent.resolve()
    raise FileNotFoundError("无法从 manifest 定位项目 config.yaml")


def _timestamp_value(item: dict[str, Any], prefix: str, unit: str | None) -> float | None:
    for key in (f"{prefix}_seconds", f"{prefix}_sec"):
        value = item.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    for key in (f"{prefix}_ms", f"{prefix}_time"):
        value = item.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if key.endswith("_ms") or unit in {"ms", "millisecond", "milliseconds"}:
                return float(value) / 1000.0
            if unit in {"s", "sec", "second", "seconds"}:
                return float(value)
            return float(value) / 1000.0
    value = item.get(prefix)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) / 1000.0 if unit in {"ms", "millisecond", "milliseconds"} else float(value)
    return None


def _entries(payload: Any) -> Iterable[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("sentences", "segments", "utterances", "words", "timestamps"):
        value = payload.get(key)
        if isinstance(value, list) and value:
            return [item for item in value if isinstance(item, dict)]
    for key in ("result", "output", "data"):
        nested = payload.get(key)
        found = list(_entries(nested))
        if found:
            return found
    return []


def _timed_lines(payload: Any) -> list[tuple[float, float, str]]:
    unit = payload.get("time_unit") if isinstance(payload, dict) else None
    lines = []
    for item in _entries(payload):
        start = _timestamp_value(item, "start", unit)
        end = _timestamp_value(item, "end", unit)
        text = next(
            (item.get(key) for key in ("text", "sentence", "word", "content") if isinstance(item.get(key), str)),
            None,
        )
        if start is None or end is None or not text or end <= start:
            continue
        lines.append((start, end, text.strip()))
    if not lines:
        raise ValueError("ASR 结果中没有可用时间戳；拒绝平均分配伪造时间轴")
    return sorted(lines, key=lambda item: (item[0], item[1]))


def _ass_time(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100))
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    secs, cents = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cents:02d}"


def _ass_color(value: str, default: str) -> str:
    raw = value.strip().lstrip("#") if isinstance(value, str) else ""
    if len(raw) != 6 or any(char not in "0123456789abcdefABCDEF" for char in raw):
        raw = default
    red, green, blue = raw[0:2], raw[2:4], raw[4:6]
    return f"&H00{blue}{green}{red}&"


def _escape_text(value: str) -> str:
    return value.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def _emphasize(text: str, keywords: list[str], emphasis: str, primary: str) -> str:
    escaped = _escape_text(text)
    for keyword in sorted((word for word in keywords if word), key=len, reverse=True):
        escaped_keyword = _escape_text(keyword)
        escaped = escaped.replace(
            escaped_keyword,
            rf"{{\1c{emphasis}}}{escaped_keyword}{{\1c{primary}}}",
        )
    return escaped


def build(manifest_path: Path, asr_path: Path, output_path: Path) -> Path:
    manifest = load_manifest(manifest_path)
    project_root = _project_root(manifest_path)
    config = load_config(project_root / "config.yaml")
    payload = json.loads(asr_path.read_text(encoding="utf-8"))
    lines = _timed_lines(payload)
    subtitle = config.raw.get("subtitle", {})
    if not isinstance(subtitle, dict):
        raise ValueError("config.subtitle 必须是映射")
    spec = config.raw["video"]["output_spec"]
    width, height = int(spec["width"]), int(spec["height"])
    font_path = str(subtitle.get("font_path", "")).strip()
    font_name = Path(font_path).stem if font_path else str(subtitle.get("font_name", "sans-serif"))
    font_size = int(subtitle.get("font_size", max(28, round(height * 0.055))))
    margin_v = int(subtitle.get("margin_v", max(72, round(height * 0.13))))
    primary = _ass_color(str(subtitle.get("primary_color", "FFFFFF")), "FFFFFF")
    outline = _ass_color(str(subtitle.get("outline_color", "000000")), "000000")
    emphasis = _ass_color(str(subtitle.get("emphasis_color", "D62828")), "D62828")
    keywords = subtitle.get("keywords", [])
    if not isinstance(keywords, list) or not all(isinstance(item, str) for item in keywords):
        raise ValueError("config.subtitle.keywords 必须是文本列表")

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary},{primary},{outline},&H70000000&,0,0,0,0,100,100,0,0,1,3,0,2,60,60,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = [
        f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Default,,0,0,0,,{_emphasize(text, keywords, emphasis, primary)}"
        for start, end, text in lines
    ]
    resolved_output = output_path if output_path.is_absolute() else manifest_path.parent / output_path
    resolved_output = resolved_output.resolve()
    resolved_output.parent.mkdir(parents=True, exist_ok=True)
    resolved_output.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    manifest.raw["assets"].append(
        {
            "kind": "subtitles",
            "path": str(resolved_output),
            "status": "generated",
            "source": str(asr_path),
        }
    )
    save_manifest(manifest_path, manifest)
    return resolved_output


def main() -> int:
    parser = argparse.ArgumentParser(description="将 ASR 真实时间戳转为 ASS 字幕")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--asr-json", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        output = build(
            Path(args.manifest).expanduser().resolve(),
            Path(args.asr_json).expanduser().resolve(),
            Path(args.output).expanduser(),
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.exit(2, f"错误: {error}\n")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
