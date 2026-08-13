"""Configurable Duomi grok-video-1.5 image-to-video adapter."""

from pathlib import Path

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError, mapped_request
from .base import CapabilitySet, GenerationResult, VideoRequest


class DuomiVideoProvider(HttpAdapter):
    name = "duomi-video"

    def __init__(self, config: ProjectConfig) -> None:
        super().__init__(config, "duomi_video", required_env="DUOMI_API_KEY")

    def capabilities(self) -> CapabilitySet:
        capabilities = super().capabilities()
        if self.settings.get("model") != "grok-video-1.5":
            raise ValueError("多米视频默认适配器只声明 grok-video-1.5")
        if (
            capabilities.aspect_ratios != frozenset({"16:9"})
            or capabilities.resolutions != frozenset({"720P"})
            or capabilities.max_duration_seconds != 5
        ):
            raise ValueError("多米 grok-video-1.5 能力声明必须保持 16:9 / 720P / 5 秒")
        return capabilities

    def generate(self, request: VideoRequest) -> GenerationResult:
        estimate = self.estimated_cost(duration_seconds=request.duration_seconds)
        try:
            image_url = request.image
            if isinstance(image_url, Path):
                image_url = self.upload_local(image_url)
            payload = mapped_request(
                self.settings,
                {
                    "model": self.settings["model"],
                    "prompt": request.prompt,
                    "image_url": image_url,
                    "aspect_ratio": request.aspect_ratio,
                    "resolution": request.resolution,
                    "duration_seconds": request.duration_seconds,
                },
            )
            submitted = self.submit_json(payload)
            final = self.poll(submitted)
            status = self.status(final)
            output_paths: tuple[Path, ...] = ()
            if status == "succeeded":
                urls = self.output_urls(final)
                if not urls:
                    raise ProviderError("missing_output", "供应商未返回视频地址")
                output_paths = (self.download(urls[0], request.output_path),)
            return GenerationResult(
                task_id=self.task_id(final) or self.task_id(submitted),
                status=status,
                output_paths=output_paths,
                estimated_cost=estimate,
                actual_cost=self.actual_cost(final),
                response_summary=self.summary(final),
            )
        except ProviderError as error:
            return GenerationResult(
                task_id=None,
                status="failed",
                output_paths=(),
                estimated_cost=estimate,
                actual_cost=None,
                response_summary={"status": "failed", "error_code": error.code},
            )
