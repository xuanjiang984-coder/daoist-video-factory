"""Configuration-driven DashScope text-to-image adapter."""

from pathlib import Path
from urllib.parse import urlparse

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError, mapped_request
from .base import GenerationResult, ImageRequest


class DashScopeImageProvider(HttpAdapter):
    name = "dashscope-image"

    def __init__(self, config: ProjectConfig) -> None:
        super().__init__(config, "dashscope_image", required_env="DASHSCOPE_API_KEY")

    def generate(self, request: ImageRequest) -> GenerationResult:
        estimate = self.estimated_cost(quantity=request.count)
        try:
            payload = mapped_request(
                self.settings,
                {
                    "model": self.settings["model"],
                    "prompt": request.prompt,
                    "size": self.settings.get("size"),
                    "count": request.count,
                },
            )
            submitted = self.submit_json(
                payload,
                extra_headers={"X-DashScope-Async": "enable"},
            )
            final = self.poll(submitted)
            status = self.status(final)
            paths: list[Path] = []
            if status == "succeeded":
                urls = self.output_urls(final)
                if not urls:
                    raise ProviderError("missing_output", "百炼未返回图片地址")
                for index, url in enumerate(urls, start=1):
                    suffix = Path(urlparse(url).path).suffix.lower()
                    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
                        suffix = ".png"
                    paths.append(self.download(url, request.output_dir / f"image-{index:03d}{suffix}"))
            return GenerationResult(
                task_id=self.task_id(final) or self.task_id(submitted),
                status=status,
                output_paths=tuple(paths),
                estimated_cost=estimate,
                actual_cost=self.actual_cost(final),
                response_summary=self.summary(final),
            )
        except ProviderError as error:
            return _failure(error, estimate)


def _failure(error: ProviderError, estimate: float | None) -> GenerationResult:
    return GenerationResult(
        task_id=None,
        status="failed",
        output_paths=(),
        estimated_cost=estimate,
        actual_cost=None,
        response_summary={"status": "failed", "error_code": error.code},
    )
