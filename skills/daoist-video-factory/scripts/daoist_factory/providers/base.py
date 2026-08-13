"""Provider contracts and normalized media-generation requests."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


NORMALIZED_STATUSES = frozenset(
    {"submitted", "running", "succeeded", "failed", "canceled"}
)


@dataclass(frozen=True)
class CapabilitySet:
    kinds: frozenset[str]
    aspect_ratios: frozenset[str]
    resolutions: frozenset[str]
    max_duration_seconds: int | None
    supports_reference_image: bool
    asynchronous: bool
    returns_task_id: bool
    returns_cost: bool
    may_watermark: bool
    required_env: tuple[str, ...]


@dataclass(frozen=True)
class GenerationResult:
    task_id: str | None
    status: str
    output_paths: tuple[Path, ...]
    estimated_cost: float | None
    actual_cost: float | None
    response_summary: dict[str, Any]

    def __post_init__(self) -> None:
        if self.status not in NORMALIZED_STATUSES:
            raise ValueError(f"非法的供应商任务状态: {self.status}")


@dataclass(frozen=True)
class ImageRequest:
    project_root: Path
    prompt: str
    output_dir: Path
    aspect_ratio: str
    resolution: str | None = None
    count: int = 1

    def __post_init__(self) -> None:
        _normalize_root_and_output(self, "output_dir")
        if not self.prompt.strip():
            raise ValueError("生图 prompt 不得为空")
        if self.count < 1:
            raise ValueError("生图数量必须大于零")


@dataclass(frozen=True)
class VideoRequest:
    project_root: Path
    prompt: str
    image: Path | str
    output_path: Path
    aspect_ratio: str
    resolution: str
    duration_seconds: float

    def __post_init__(self) -> None:
        _normalize_root_and_output(self, "output_path")
        object.__setattr__(self, "image", _normalize_local_input(self.project_root, self.image))
        if not self.prompt.strip():
            raise ValueError("视频 prompt 不得为空")
        if self.duration_seconds <= 0:
            raise ValueError("视频时长必须大于零")


@dataclass(frozen=True)
class SpeechRequest:
    project_root: Path
    text: str
    output_path: Path
    voice_id: str
    rate: float = 1.0
    pitch: float = 1.0
    volume: int = 60

    def __post_init__(self) -> None:
        _normalize_root_and_output(self, "output_path")
        if not self.text.strip():
            raise ValueError("语音文本不得为空")
        if not self.voice_id.strip():
            raise ValueError("voice_id 必须由用户配置")


@dataclass(frozen=True)
class AsrRequest:
    project_root: Path
    audio_path: Path
    output_path: Path

    def __post_init__(self) -> None:
        _normalize_root_and_output(self, "output_path")
        object.__setattr__(
            self,
            "audio_path",
            _resolve_local_input(self.project_root, self.audio_path),
        )


@dataclass(frozen=True)
class VisionRequest:
    project_root: Path
    image_path: Path
    question: str
    output_path: Path
    expected_text: str | None = None

    def __post_init__(self) -> None:
        _normalize_root_and_output(self, "output_path")
        object.__setattr__(
            self,
            "image_path",
            _resolve_local_input(self.project_root, self.image_path),
        )
        if not self.question.strip():
            raise ValueError("视觉检查问题不得为空")


@runtime_checkable
class ImageProvider(Protocol):
    name: str

    def capabilities(self) -> CapabilitySet: ...

    def generate(self, request: ImageRequest) -> GenerationResult: ...


@runtime_checkable
class VideoProvider(Protocol):
    name: str

    def capabilities(self) -> CapabilitySet: ...

    def generate(self, request: VideoRequest) -> GenerationResult: ...


@runtime_checkable
class SpeechProvider(Protocol):
    name: str

    def capabilities(self) -> CapabilitySet: ...

    def synthesize(self, request: SpeechRequest) -> GenerationResult: ...


@runtime_checkable
class AsrProvider(Protocol):
    name: str

    def capabilities(self) -> CapabilitySet: ...

    def transcribe(self, request: AsrRequest) -> GenerationResult: ...


@runtime_checkable
class VisionProvider(Protocol):
    name: str

    def capabilities(self) -> CapabilitySet: ...

    def inspect(self, request: VisionRequest) -> GenerationResult: ...


def _normalize_root_and_output(instance: object, field_name: str) -> None:
    root = Path(getattr(instance, "project_root")).expanduser().resolve()
    output = Path(getattr(instance, field_name)).expanduser()
    if not output.is_absolute():
        output = root / output
    output = output.resolve()
    _require_within_project(output, root)
    object.__setattr__(instance, "project_root", root)
    object.__setattr__(instance, field_name, output)


def _normalize_local_input(project_root: Path, value: Path | str) -> Path | str:
    if isinstance(value, Path):
        return _resolve_local_input(project_root, value)
    if value.startswith("https://"):
        return value
    return _resolve_local_input(project_root, Path(value))


def _resolve_local_input(project_root: Path, value: Path) -> Path:
    path = value.expanduser()
    if not path.is_absolute():
        path = project_root / path
    return path.resolve()


def _require_within_project(path: Path, project_root: Path) -> None:
    try:
        path.relative_to(project_root)
    except ValueError as error:
        raise ValueError(f"输出路径必须位于项目目录内: {path}") from error
