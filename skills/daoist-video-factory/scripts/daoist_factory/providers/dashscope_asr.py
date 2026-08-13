"""Configuration-driven DashScope ASR adapter with normalized JSON output."""

import json
from pathlib import Path
from typing import Any

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError, extract_field, mapped_request
from .base import AsrRequest, GenerationResult


class DashScopeAsrProvider(HttpAdapter):
    name = "dashscope-asr"

    def __init__(self, config: ProjectConfig) -> None:
        super().__init__(config, "dashscope_asr", required_env="DASHSCOPE_API_KEY")

    def transcribe(self, request: AsrRequest) -> GenerationResult:
        estimate = self.estimated_cost()
        try:
            audio_url = self.upload_local(request.audio_path)
            payload = mapped_request(
                self.settings,
                {"model": self.settings["model"], "audio_url": audio_url},
            )
            submitted = self.submit_json(payload)
            final = self.poll(submitted)
            status = self.status(final)
            result_payload = self._transcript_payload(final)
            transcript_path: tuple[Path, ...] = ()
            if result_payload is not None:
                status = "succeeded"
                normalized = self._normalize_transcript(result_payload)
                request.output_path.parent.mkdir(parents=True, exist_ok=True)
                request.output_path.write_text(
                    json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8",
                )
                transcript_path = (request.output_path,)
            elif status == "succeeded":
                raise ProviderError("missing_transcript", "百炼未返回转写文本")
            summary = self.summary(final)
            summary["status"] = status
            return GenerationResult(
                task_id=self.task_id(final) or self.task_id(submitted),
                status=status,
                output_paths=transcript_path,
                estimated_cost=estimate,
                actual_cost=self.actual_cost(final),
                response_summary=summary,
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

    def _transcript_payload(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        urls = self.output_urls(payload)
        if urls:
            return self.fetch_json(urls[0])
        mapping = self._mapping()
        text = extract_field(payload, mapping.get("transcript", "output.text"))
        if isinstance(text, str):
            return payload
        return None

    def _normalize_transcript(self, payload: dict[str, Any]) -> dict[str, Any]:
        mapping = self._mapping()
        text = extract_field(payload, mapping.get("transcript", "output.text"))
        sentences = extract_field(payload, mapping.get("sentences", "output.sentences"))
        timestamps = extract_field(payload, mapping.get("timestamps", "output.timestamps"))
        if not isinstance(text, str):
            raise ProviderError("missing_transcript", "百炼未返回转写文本")
        return {
            "full_text": text,
            "sentences": sentences if isinstance(sentences, list) else [],
            "timestamps": timestamps if isinstance(timestamps, list) else [],
        }
