"""Strict HTTPS template for user-configured image and video providers."""

from pathlib import Path
from typing import Any

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError, mapped_request
from .base import GenerationResult, ImageRequest, VideoRequest


class CustomHttpProvider(HttpAdapter):
    name = "custom"

    def __init__(self, config: ProjectConfig) -> None:
        role = _selected_custom_role(config)
        setting_name = f"custom_{role}"
        settings = config.raw.get("provider_settings", {}).get(setting_name, {})
        env_name = str(settings.get("api_key_env", "")).strip()
        if not env_name:
            raise ValueError(f"provider_settings.{setting_name}.api_key_env 不得为空")
        self.role = role
        super().__init__(config, setting_name, required_env=env_name)
        self._url("submit_path")
        if self.capabilities().asynchronous:
            self._url("status_path", task_id="validation-task-id")

    def generate(self, request: ImageRequest | VideoRequest) -> GenerationResult:
        expected_role = "image" if isinstance(request, ImageRequest) else "video"
        if self.role != expected_role:
            raise ValueError(f"自定义供应商配置为 {self.role}，不能执行 {expected_role}")
        if isinstance(request, ImageRequest):
            return self._generate_image(request)
        return self._generate_video(request)

    def _generate_image(self, request: ImageRequest) -> GenerationResult:
        estimate = self.estimated_cost(quantity=request.count)
        values = {
            "model": self.settings["model"],
            "prompt": request.prompt,
            "aspect_ratio": request.aspect_ratio,
            "resolution": request.resolution,
            "count": request.count,
        }
        return self._execute(values, request.output_dir, estimate)

    def _generate_video(self, request: VideoRequest) -> GenerationResult:
        estimate = self.estimated_cost(duration_seconds=request.duration_seconds)
        try:
            image_url = request.image
            if isinstance(image_url, Path):
                image_url = self.upload_local(image_url)
            values = {
                "model": self.settings["model"],
                "prompt": request.prompt,
                "image_url": image_url,
                "aspect_ratio": request.aspect_ratio,
                "resolution": request.resolution,
                "duration_seconds": request.duration_seconds,
            }
            return self._execute(values, request.output_path, estimate)
        except ProviderError as error:
            return _failure(error, estimate)

    def _execute(
        self,
        values: dict[str, Any],
        destination: Path,
        estimate: float | None,
    ) -> GenerationResult:
        try:
            submitted = self.submit_json(mapped_request(self.settings, values))
            final = self.poll(submitted)
            status = self.status(final)
            paths: list[Path] = []
            if status == "succeeded":
                urls = self.output_urls(final)
                if not urls:
                    raise ProviderError("missing_output", "自定义供应商未返回输出地址")
                if destination.suffix:
                    paths.append(self.download(urls[0], destination))
                else:
                    for index, url in enumerate(urls, start=1):
                        paths.append(self.download(url, destination / f"output-{index:03d}.bin"))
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


def _selected_custom_role(config: ProjectConfig) -> str:
    providers = config.raw.get("providers", {})
    roles = [
        role
        for role in ("image", "video")
        if isinstance(providers, dict) and providers.get(role) == "custom"
    ]
    if len(roles) != 1:
        raise ValueError("选择 custom 时必须且只能有一个 image/video 角色使用它")
    return roles[0]


def _failure(error: ProviderError, estimate: float | None) -> GenerationResult:
    return GenerationResult(
        task_id=None,
        status="failed",
        output_paths=(),
        estimated_cost=estimate,
        actual_cost=None,
        response_summary={"status": "failed", "error_code": error.code},
    )
