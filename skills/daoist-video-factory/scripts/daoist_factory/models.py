"""Shared data types for the Daoist video factory."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any


class Stage(str, Enum):
    INITIALIZED = "initialized"
    RESEARCH_OPTIONAL = "research_optional"
    SCRIPT_REVIEW = "script_review"
    STORYBOARD_REVIEW = "storyboard_review"
    IMAGES_REVIEW = "images_review"
    VOICE_REVIEW = "voice_review"
    VIDEOS_REVIEW = "videos_review"
    FINAL_REVIEW = "final_review"
    DELIVERY_READY = "delivery_ready"


@dataclass(frozen=True)
class ProjectConfig:
    root: Path
    raw: dict[str, Any]


@dataclass
class Manifest:
    raw: dict[str, Any]


@dataclass(frozen=True)
class TaskRecord:
    provider: str
    kind: str
    task_id: str | None
    status: str
    estimated_cost: float | None
    actual_cost: float | None
    outputs: tuple[str, ...]
    error: str | None
