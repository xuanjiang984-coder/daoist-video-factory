"""Human-approval, provider-capability, and episode-budget guards."""

from .models import Manifest
from .providers.base import CapabilitySet


class GuardError(RuntimeError):
    """Raised when a paid generation action is not allowed."""


def assert_gate_approved(manifest: Manifest, gate: str) -> None:
    approval = manifest.raw.get("approvals", {}).get(gate, {})
    if approval.get("status") != "approved":
        raise GuardError(f"审核节点尚未批准: {gate}")


def assert_capability(capabilities: CapabilitySet, request: object) -> None:
    ratio = getattr(request, "aspect_ratio", None)
    resolution = getattr(request, "resolution", None)
    duration = getattr(request, "duration_seconds", None)
    if ratio and ratio not in capabilities.aspect_ratios:
        raise GuardError(f"供应商不支持画幅: {ratio}")
    if resolution and resolution not in capabilities.resolutions:
        raise GuardError(f"供应商不支持分辨率: {resolution}")
    if duration and capabilities.max_duration_seconds is not None:
        if duration > capabilities.max_duration_seconds:
            raise GuardError(f"单次时长超过上限: {duration}")


def assert_budget(manifest: Manifest, estimated_cost: float | None) -> None:
    if estimated_cost is None:
        raise GuardError("费用未知，必须由用户单独确认")
    if estimated_cost < 0:
        raise GuardError("预计费用不得为负数")
    budget = float(manifest.raw["budget"]["limit"])
    spent = float(manifest.raw["budget"].get("spent", 0))
    if spent + estimated_cost > budget:
        raise GuardError("预计费用超过本期预算")


def assert_generation_allowed(
    manifest: Manifest,
    gate: str,
    capabilities: CapabilitySet,
    request: object,
    estimated_cost: float | None,
) -> None:
    assert_gate_approved(manifest, gate)
    assert_capability(capabilities, request)
    assert_budget(manifest, estimated_cost)
