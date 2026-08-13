"""Configuration-driven DashScope CosyVoice speech adapter."""

from pathlib import Path

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError, mapped_request
from .base import GenerationResult, SpeechRequest


class DashScopeSpeechProvider(HttpAdapter):
    name = "dashscope-speech"

    def __init__(self, config: ProjectConfig) -> None:
        super().__init__(config, "dashscope_speech", required_env="DASHSCOPE_API_KEY")

    def synthesize(self, request: SpeechRequest) -> GenerationResult:
        estimate = self.estimated_cost(quantity=len(request.text))
        try:
            configured_voice = str(self.config.raw.get("audio", {}).get("voice_id", "")).strip()
            if not configured_voice or request.voice_id != configured_voice:
                raise ProviderError(
                    "voice_not_configured",
                    "voice_id 必须与用户 config.audio.voice_id 一致",
                )
            payload = mapped_request(
                self.settings,
                {
                    "model": self.settings["model"],
                    "text": request.text,
                    "voice_id": request.voice_id,
                    "rate": request.rate,
                    "pitch": request.pitch,
                    "volume": request.volume,
                },
            )
            submitted = self.submit_json(payload)
            final = self.poll(submitted)
            status = self.status(final)
            paths: tuple[Path, ...] = ()
            if status == "succeeded":
                urls = self.output_urls(final)
                if not urls:
                    raise ProviderError("missing_output", "百炼未返回音频地址")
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
