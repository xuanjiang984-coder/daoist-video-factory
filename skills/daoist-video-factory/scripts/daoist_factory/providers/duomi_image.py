"""Duomi gpt-image-2 adapter."""

from pathlib import Path
from urllib.parse import urlparse

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError
from .base import GenerationResult, ImageRequest


class DuomiImageProvider(HttpAdapter):
    name = "duomi-image"

    def __init__(self, config: ProjectConfig) -> None:
        super().__init__(config, "duomi_image", required_env="DUOMI_API_KEY")

    def generate(self, request: ImageRequest) -> GenerationResult:
        estimate = self.estimated_cost(quantity=request.count)
        try:
            payload = self.submit_json(
                {
                    "model": self.settings["model"],
                    "prompt": request.prompt,
                    "size": self.settings.get("size"),
                    "n": request.count,
                }
            )
            final = self.poll(payload)
            status = self.status(final)
            task_id = self.task_id(final) or self.task_id(payload)
            output_paths: list[Path] = []
            if status == "succeeded":
                urls = self.output_urls(final)
                if not urls:
                    raise ProviderError("missing_output", "供应商未返回图片地址")
                for index, url in enumerate(urls, start=1):
                    suffix = _safe_image_suffix(url)
                    output_paths.append(
                        self.download(url, request.output_dir / f"image-{index:03d}{suffix}")
                    )
            return GenerationResult(
                task_id=task_id,
                status=status,
                output_paths=tuple(output_paths),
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


def _safe_image_suffix(url: str) -> str:
    suffix = Path(urlparse(url).path).suffix.lower()
    return suffix if suffix in {".png", ".jpg", ".jpeg", ".webp"} else ".png"
