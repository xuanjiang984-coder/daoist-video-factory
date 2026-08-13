"""Configuration-driven Qwen-VL image inspection and OCR adapter."""

import json
from typing import Any

from ..models import ProjectConfig
from ._http import HttpAdapter, ProviderError, extract_field, mapped_request
from .base import GenerationResult, VisionRequest


class DashScopeVisionProvider(HttpAdapter):
    name = "dashscope-vision"

    def __init__(self, config: ProjectConfig) -> None:
        super().__init__(config, "dashscope_vision", required_env="DASHSCOPE_API_KEY")

    def inspect(self, request: VisionRequest) -> GenerationResult:
        estimate = self.estimated_cost()
        try:
            image_url = self.upload_local(request.image_path)
            payload = mapped_request(
                self.settings,
                {
                    "model": self.settings["model"],
                    "image_url": image_url,
                    "question": request.question,
                },
            )
            submitted = self.submit_json(payload)
            final = self.poll(submitted)
            observed = self._observed_text(final)
            if observed is None:
                status = self.status(final)
                if status == "succeeded":
                    raise ProviderError("missing_visual_result", "百炼未返回视觉检查结果")
                return GenerationResult(
                    task_id=self.task_id(final) or self.task_id(submitted),
                    status=status,
                    output_paths=(),
                    estimated_cost=estimate,
                    actual_cost=self.actual_cost(final),
                    response_summary=self.summary(final),
                )
            result: dict[str, Any] = {
                "question": request.question,
                "observed_text": observed,
            }
            if request.expected_text is not None:
                result.update(
                    {
                        "expected_text": request.expected_text,
                        "matches": observed == request.expected_text,
                    }
                )
            request.output_path.parent.mkdir(parents=True, exist_ok=True)
            request.output_path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            summary = self.summary(final)
            summary["status"] = "succeeded"
            return GenerationResult(
                task_id=self.task_id(final) or self.task_id(submitted),
                status="succeeded",
                output_paths=(request.output_path,),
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

    def _observed_text(self, payload: dict[str, Any]) -> str | None:
        path = self._mapping().get("observed_text", "output.text")
        value = extract_field(payload, path)
        return value if isinstance(value, str) else None
