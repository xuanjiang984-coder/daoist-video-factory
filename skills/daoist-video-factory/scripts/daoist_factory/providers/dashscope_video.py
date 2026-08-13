"""Configuration-driven DashScope image-to-video adapter."""

from pathlib import Path

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError, mapped_request
from .base import GenerationResult, VideoRequest


class DashScopeVideoProvider(HttpAdapter):
    name = "dashscope-video"

    def __init__(self, config: ProjectConfig) -> None:
        super().__init__(config, "dashscope_video", required_env="DASHSCOPE_API_KEY")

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
                    "resolution": request.resolution,
                    "duration_seconds": request.duration_seconds,
                },
            )
            submitted = self.submit_json(
                payload,
                extra_headers={"X-DashScope-Async": "enable"},
            )
            final = self.poll(submitted)
            status = self.status(final)
            paths: tuple[Path, ...] = ()
            if status == "succeeded":
                urls = self.output_urls(final)
                if not urls:
                    raise ProviderError("missing_output", "百炼未返回视频地址")
                paths = (self.download(urls[0], request.output_path),)
            return GenerationResult(
                task_id=self.task_id(final) or self.task_id(submitted),
                status=status,
                output_paths=paths,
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
