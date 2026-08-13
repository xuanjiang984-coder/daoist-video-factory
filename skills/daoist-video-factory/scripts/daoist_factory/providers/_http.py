"""Small, single-attempt HTTPS primitives shared by provider adapters."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urljoin, urlparse

import requests

from ..models import ProjectConfig
from .base import CapabilitySet


class ProviderError(RuntimeError):
    """A provider failure containing only a safe, local error code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class HttpAdapter:
    """Configuration-backed HTTP adapter with no submission retry behavior."""

    def __init__(
        self,
        config: ProjectConfig,
        setting_name: str,
        *,
        required_env: str,
    ) -> None:
        self.config = config
        self.setting_name = setting_name
        settings = config.raw.get("provider_settings", {}).get(setting_name)
        if not isinstance(settings, dict):
            raise ValueError(f"缺少供应商配置: provider_settings.{setting_name}")
        self.settings: dict[str, Any] = settings
        configured_env = str(settings.get("api_key_env", required_env)).strip()
        if configured_env != required_env:
            raise ValueError(
                f"provider_settings.{setting_name}.api_key_env 必须为 {required_env}"
            )
        self.required_env = required_env

    def capabilities(self) -> CapabilitySet:
        raw = self.settings.get("capabilities")
        if not isinstance(raw, dict):
            raise ValueError(f"供应商能力声明缺失: {self.setting_name}")
        boolean_fields = (
            "supports_reference_image",
            "asynchronous",
            "returns_task_id",
            "returns_cost",
            "may_watermark",
        )
        unresolved = [name for name in boolean_fields if not isinstance(raw.get(name), bool)]
        if unresolved:
            raise ValueError(f"供应商能力尚未确认: {', '.join(unresolved)}")
        duration = raw.get("max_duration_seconds")
        if duration is not None:
            if isinstance(duration, bool) or not isinstance(duration, (int, float)):
                raise ValueError("供应商最大时长必须为数字或 null")
            duration = int(duration)
        return CapabilitySet(
            kinds=frozenset(_string_list(raw, "kinds")),
            aspect_ratios=frozenset(_string_list(raw, "aspect_ratios")),
            resolutions=frozenset(_string_list(raw, "resolutions")),
            max_duration_seconds=duration,
            supports_reference_image=raw["supports_reference_image"],
            asynchronous=raw["asynchronous"],
            returns_task_id=raw["returns_task_id"],
            returns_cost=raw["returns_cost"],
            may_watermark=raw["may_watermark"],
            required_env=(self.required_env,),
        )

    def submit_json(
        self,
        payload: Mapping[str, Any],
        *,
        extra_headers: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        return self._json_request(
            "POST",
            self._url("submit_path"),
            json=dict(payload),
            extra_headers=extra_headers,
        )

    def fetch_json(self, url: str) -> dict[str, Any]:
        if not _is_https(url):
            raise ProviderError("insecure_output_url", "供应商输出地址必须使用 HTTPS")
        return self._json_request("GET", url)

    def poll(self, initial: dict[str, Any]) -> dict[str, Any]:
        task_id = self.task_id(initial)
        status = self.status(initial)
        if not self.capabilities().asynchronous or not task_id:
            return initial
        if status not in {"submitted", "running"}:
            return initial
        status_path = str(self.settings.get("status_path", "")).strip()
        if not status_path:
            return initial
        interval = _positive_number(self.settings.get("poll_interval_seconds", 2), 2)
        max_seconds = _positive_number(self.settings.get("max_poll_seconds", 0), 0)
        if max_seconds == 0:
            return initial
        deadline = time.monotonic() + max_seconds
        latest = initial
        while time.monotonic() < deadline:
            time.sleep(min(interval, max(0, deadline - time.monotonic())))
            latest = self._json_request(
                "GET",
                self._url("status_path", task_id=task_id),
            )
            if self.status(latest) not in {"submitted", "running"}:
                break
        return latest

    def upload_local(self, path: Path) -> str:
        upload_path = str(self.settings.get("upload_path", "")).strip()
        if not upload_path:
            raise ProviderError(
                "local_upload_not_configured",
                "本地文件上传地址尚未配置",
            )
        if not path.is_file():
            raise ProviderError("input_file_missing", f"输入文件不存在: {path}")
        field_name = str(self.settings.get("upload_field", "file")).strip() or "file"
        try:
            with path.open("rb") as source:
                response = requests.post(
                    self._url("upload_path"),
                    headers=self._headers(),
                    files={field_name: (path.name, source)},
                    timeout=self._timeout(),
                )
        except requests.RequestException as error:
            raise ProviderError("network_error", "供应商网络请求失败") from error
        payload = self._decode_json(response)
        upload_url = _extract(payload, self._mapping().get("upload_url", "url"))
        if not isinstance(upload_url, str) or not _is_https(upload_url):
            raise ProviderError("invalid_upload_response", "上传响应未返回 HTTPS URL")
        return upload_url

    def download(self, url: str, destination: Path) -> Path:
        if not _is_https(url):
            raise ProviderError("insecure_output_url", "供应商输出地址必须使用 HTTPS")
        try:
            response = requests.get(url, stream=True, timeout=self._timeout())
            response.raise_for_status()
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("wb") as output:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        output.write(chunk)
        except requests.RequestException as error:
            destination.unlink(missing_ok=True)
            raise ProviderError("download_failed", "供应商输出下载失败") from error
        return destination

    def task_id(self, payload: Mapping[str, Any]) -> str | None:
        value = _extract(payload, self._mapping().get("task_id", "output.task_id"))
        return str(value) if value not in (None, "") else None

    def status(self, payload: Mapping[str, Any]) -> str:
        raw = _extract(payload, self._mapping().get("status", "output.task_status"))
        if raw in (None, "") and self.output_urls(payload):
            return "succeeded"
        aliases = {
            "pending": "submitted",
            "queued": "submitted",
            "submitted": "submitted",
            "processing": "running",
            "running": "running",
            "success": "succeeded",
            "succeeded": "succeeded",
            "finished": "succeeded",
            "failed": "failed",
            "error": "failed",
            "canceled": "canceled",
            "cancelled": "canceled",
        }
        configured = self.settings.get("status_mapping", {})
        if isinstance(configured, dict):
            aliases.update({str(key).lower(): str(value) for key, value in configured.items()})
        normalized = aliases.get(str(raw).lower())
        if normalized not in {"submitted", "running", "succeeded", "failed", "canceled"}:
            return "failed"
        return normalized

    def output_urls(self, payload: Mapping[str, Any]) -> tuple[str, ...]:
        raw = _extract(payload, self._mapping().get("output_urls", "output.results"))
        return tuple(url for url in _collect_urls(raw) if _is_https(url))

    def actual_cost(self, payload: Mapping[str, Any]) -> float | None:
        raw = _extract(payload, self._mapping().get("actual_cost", "usage.cost"))
        return _optional_cost(raw)

    def estimated_cost(self, *, quantity: int = 1, duration_seconds: float = 0) -> float | None:
        absolute = _optional_cost(self.settings.get("estimated_cost"))
        if absolute is not None:
            return absolute
        per_item = _optional_cost(self.settings.get("price_per_item"))
        if per_item is not None:
            return per_item * quantity
        per_second = _optional_cost(self.settings.get("price_per_second"))
        if per_second is not None:
            return per_second * duration_seconds
        return None

    def summary(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        mapping = self._mapping()
        summary: dict[str, Any] = {
            "request_id": _extract(payload, mapping.get("request_id", "request_id")),
            "task_id": self.task_id(payload),
            "status": self.status(payload),
            "model": self.settings.get("model"),
            "error_code": _extract(payload, mapping.get("error_code", "code")),
        }
        usage = _extract(payload, mapping.get("usage", "usage"))
        if isinstance(usage, dict):
            summary["usage"] = _safe_usage(usage)
        return {key: value for key, value in summary.items() if value not in (None, "", {})}

    def _json_request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        extra_headers = kwargs.pop("extra_headers", None)
        headers = self._headers()
        if extra_headers:
            headers.update(extra_headers)
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                timeout=self._timeout(),
                **kwargs,
            )
        except requests.RequestException as error:
            raise ProviderError("network_error", "供应商网络请求失败") from error
        return self._decode_json(response)

    def _decode_json(self, response: requests.Response) -> dict[str, Any]:
        if not 200 <= response.status_code < 300:
            raise ProviderError(
                f"http_{response.status_code}",
                f"供应商返回 HTTP {response.status_code}",
            )
        try:
            payload = response.json()
        except ValueError as error:
            raise ProviderError("invalid_json", "供应商响应不是有效 JSON") from error
        if not isinstance(payload, dict):
            raise ProviderError("invalid_response", "供应商响应必须是 JSON 对象")
        return payload

    def _headers(self) -> dict[str, str]:
        key = os.environ.get(self.required_env, "").strip()
        if not key:
            raise ProviderError("missing_credentials", f"缺少环境变量: {self.required_env}")
        header_name = str(self.settings.get("auth_header", "Authorization")).strip()
        scheme = str(self.settings.get("auth_scheme", "Bearer")).strip()
        auth_value = f"{scheme} {key}".strip()
        return {header_name: auth_value, "Accept": "application/json"}

    def _timeout(self) -> tuple[float, float]:
        connect = _positive_number(self.settings.get("connect_timeout_seconds", 10), 10)
        read = _positive_number(self.settings.get("read_timeout_seconds", 60), 60)
        return connect, read

    def _url(self, field_name: str, *, task_id: str | None = None) -> str:
        base_url = str(self.settings.get("base_url", "")).strip()
        path = str(self.settings.get(field_name, "")).strip()
        if task_id is not None:
            path = path.replace("{task_id}", task_id)
        url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
        if not _is_https(url):
            raise ProviderError("https_required", "供应商地址必须使用 HTTPS")
        return url

    def _mapping(self) -> dict[str, str]:
        mapping = self.settings.get("field_mapping", {})
        if not isinstance(mapping, dict):
            raise ValueError(f"provider_settings.{self.setting_name}.field_mapping 必须是映射")
        return {str(key): str(value) for key, value in mapping.items()}


def failure_result(error: ProviderError, estimated_cost: float | None) -> dict[str, Any]:
    return {"status": "failed", "error_code": error.code, "estimated_cost": estimated_cost}


def extract_field(payload: Any, dotted_path: str) -> Any:
    """Extract a configured dotted field without evaluating expressions."""
    return _extract(payload, dotted_path)


def mapped_request(settings: Mapping[str, Any], values: Mapping[str, Any]) -> dict[str, Any]:
    """Map canonical request fields to simple provider JSON field names."""
    mapping = settings.get("request_mapping", {})
    if not isinstance(mapping, dict):
        raise ValueError("request_mapping 必须是映射")
    payload: dict[str, Any] = {}
    for canonical_name, value in values.items():
        provider_name = mapping.get(canonical_name, canonical_name)
        if not isinstance(provider_name, str) or not provider_name.strip():
            raise ValueError(f"请求字段映射无效: {canonical_name}")
        _assign_dotted(payload, provider_name, value)
    return payload


def _extract(payload: Any, dotted_path: str) -> Any:
    value = payload
    for part in dotted_path.split("."):
        if not part:
            continue
        if isinstance(value, dict):
            value = value.get(part)
        elif isinstance(value, list) and part.isdigit():
            index = int(part)
            value = value[index] if index < len(value) else None
        else:
            return None
    return value


def _assign_dotted(payload: dict[str, Any], dotted_path: str, value: Any) -> None:
    parts = [part for part in dotted_path.split(".") if part]
    if not parts:
        raise ValueError("请求字段映射不得为空")
    target = payload
    for part in parts[:-1]:
        child = target.setdefault(part, {})
        if not isinstance(child, dict):
            raise ValueError(f"请求字段映射冲突: {dotted_path}")
        target = child
    target[parts[-1]] = value


def _collect_urls(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        urls: list[str] = []
        for item in value:
            urls.extend(_collect_urls(item))
        return urls
    if isinstance(value, dict):
        urls = []
        for key in ("url", "output_url", "video_url", "image_url", "audio_url"):
            if key in value:
                urls.extend(_collect_urls(value[key]))
        return urls
    return []


def _safe_usage(value: Mapping[str, Any]) -> dict[str, Any]:
    safe: dict[str, Any] = {}
    forbidden = ("key", "secret", "auth", "prompt", "input", "content", "binary")
    for key, item in value.items():
        normalized_key = str(key).lower()
        if any(marker in normalized_key for marker in forbidden):
            continue
        if isinstance(item, (str, int, float, bool)) or item is None:
            safe[str(key)] = item
    return safe


def _optional_cost(value: Any) -> float | None:
    if value is None or value == "unknown" or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and value >= 0:
        return float(value)
    return None


def _string_list(mapping: Mapping[str, Any], field_name: str) -> list[str]:
    value = mapping.get(field_name)
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"供应商能力字段 {field_name} 必须是文本列表")
    return value


def _positive_number(value: Any, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return default
    return float(value)


def _is_https(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.netloc)
