"""Explicit provider registry for the Daoist video factory."""

from collections.abc import Callable
from typing import Any

from ..models import ProjectConfig
from .base import (
    AsrProvider,
    AsrRequest,
    CapabilitySet,
    GenerationResult,
    ImageProvider,
    ImageRequest,
    SpeechProvider,
    SpeechRequest,
    VideoProvider,
    VideoRequest,
    VisionProvider,
    VisionRequest,
)
from .custom import CustomHttpProvider
from .dashscope_asr import DashScopeAsrProvider
from .dashscope_image import DashScopeImageProvider
from .dashscope_speech import DashScopeSpeechProvider
from .dashscope_video import DashScopeVideoProvider
from .dashscope_vision import DashScopeVisionProvider
from .duomi_image import DuomiImageProvider
from .duomi_video import DuomiVideoProvider


ProviderFactory = Callable[[ProjectConfig], Any]

PROVIDER_FACTORIES: dict[str, ProviderFactory] = {
    "duomi-image": DuomiImageProvider,
    "duomi-video": DuomiVideoProvider,
    "dashscope-image": DashScopeImageProvider,
    "dashscope-video": DashScopeVideoProvider,
    "dashscope-speech": DashScopeSpeechProvider,
    "dashscope-asr": DashScopeAsrProvider,
    "dashscope-vision": DashScopeVisionProvider,
    "custom": CustomHttpProvider,
}


def get_provider(name: str, config: ProjectConfig) -> Any:
    """Instantiate one provider from the explicit allowlist."""
    try:
        factory = PROVIDER_FACTORIES[name]
    except KeyError as error:
        raise ValueError(f"未知供应商: {name}") from error
    return factory(config)


__all__ = [
    "AsrProvider",
    "AsrRequest",
    "CapabilitySet",
    "GenerationResult",
    "ImageProvider",
    "ImageRequest",
    "PROVIDER_FACTORIES",
    "SpeechProvider",
    "SpeechRequest",
    "VideoProvider",
    "VideoRequest",
    "VisionProvider",
    "VisionRequest",
    "get_provider",
]
