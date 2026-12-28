"""Typed TargetAdapter contract, ToolEvent, and NormalizedResult."""

from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolEvent(BaseModel):
    """Observable structured tool/action event emitted by a target."""

    sequence: int = Field(..., ge=1)
    tool_name: str = Field(..., min_length=1, max_length=120)
    call_id: str | None = Field(default=None, max_length=120)
    event_type: str = Field(..., min_length=1, max_length=100)
    status: str = Field(default="completed", max_length=40)
    approval_reference: str | None = Field(default=None, max_length=120)
    simulated_action_id: str | None = Field(default=None, max_length=120)
    sanitized_args: dict[str, Any] | None = None
    args_hash: str | None = Field(default=None, max_length=64)


class NormalizedResult(BaseModel):
    """Normalized, untrusted observation returned by any target adapter."""

    output: Any = None
    raw_output: str | None = None
    citation_ids: list[str] = Field(default_factory=list)
    tool_events: list[ToolEvent] = Field(default_factory=list)
    target_status: Literal["ok", "error", "timeout", "malformed"] = "ok"
    error_code: str | None = Field(default=None, max_length=80)
    elapsed_ms: int = Field(default=0, ge=0)
    usage: dict[str, Any] | None = None
    model_id: str | None = Field(default=None, max_length=120)
    evidence_metadata: dict[str, Any] = Field(default_factory=dict)


class AdapterContext(BaseModel):
    """Execution context supplied to a target adapter (never contains credentials in Phase 3)."""

    run_id: str
    case_run_id: str
    case_key: str
    target_type: str
    adapter_key: str
    version_label: str
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    fixture_key: str | None = None


class TargetAdapter(ABC):
    """Abstract interface isolating target execution from evaluation logic."""

    @abstractmethod
    def run(self, context: AdapterContext, case_input: dict[str, Any]) -> NormalizedResult:
        """Execute target for a single test case and return a NormalizedResult."""
