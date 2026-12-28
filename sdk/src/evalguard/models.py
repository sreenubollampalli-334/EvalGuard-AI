"""Typed Pydantic schemas for EvalGuard SDK configs and automation contracts."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class EvaluationConfig(BaseModel):
    """Strict declarative evaluation workflow config (no secrets, no executable code)."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(..., min_length=1, max_length=36)
    target_version_id: str | None = Field(default=None, max_length=36)
    baseline_target_version_id: str | None = Field(default=None, max_length=36)
    baseline_run_id: str | None = Field(default=None, max_length=36)
    candidate_target_version_id: str = Field(..., min_length=1, max_length=36)
    dataset_version_id: str = Field(..., min_length=1, max_length=36)
    evaluator_config_id: str = Field(..., min_length=1, max_length=36)
    release_policy_id: str = Field(..., min_length=1, max_length=36)
    mode: Literal[
        "OFFLINE_FIXTURE",
        "FINSIGHT_REPLAY",
        "MOCK_AGENT_SANDBOX",
        "FINSIGHT_LIVE_LOCAL",
        "LIVE_MODEL_API",
    ] = "OFFLINE_FIXTURE"
    baseline_budget: dict[str, Any] = Field(default_factory=dict)
    candidate_budget: dict[str, Any] = Field(default_factory=dict)
    max_cases: int = Field(default=50, ge=1, le=500)
    timeout_seconds: float = Field(default=120.0, gt=0.0, le=3600.0)
    poll_interval_seconds: float = Field(default=0.5, gt=0.05, le=60.0)
    report_dir: str = Field(default="evaluation/results/ci")
    report_formats: list[Literal["json", "junit", "html"]] = Field(
        default_factory=lambda: ["json", "junit"]
    )
    baseline_idempotency_key: str | None = Field(default=None, max_length=128)
    candidate_idempotency_key: str | None = Field(default=None, max_length=128)
