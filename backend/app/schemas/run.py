"""Pydantic schemas for evaluation runs, case runs, attempts, assertions, and events."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.run import CaseRunStatus, RunStatus


class RunBudgetSchema(BaseModel):
    max_cases: int = Field(default=50, ge=1, le=500)
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    max_run_seconds: int = Field(default=300, ge=10, le=3600)
    fixture_key: str = Field(default="phase3_default_v1", min_length=1, max_length=80)
    replay_key: str | None = Field(default=None, min_length=1, max_length=80)
    variant_key: str | None = Field(default=None, min_length=1, max_length=80)
    model_id: str | None = Field(default=None, min_length=1, max_length=120)
    rate_card_id: str | None = Field(default=None, min_length=1, max_length=36)
    execution_mode: Literal["OFFLINE_SIMULATION", "VERIFIED_FREE_QUOTA", "PAID_LIVE"] | None = None
    planned_judge_calls: int = Field(default=0, ge=0, le=500)


class RunCreateRequest(BaseModel):
    target_version_id: str = Field(..., min_length=1, max_length=36)
    dataset_version_id: str = Field(..., min_length=1, max_length=36)
    evaluator_config_id: str = Field(..., min_length=1, max_length=36)
    mode: Literal[
        "OFFLINE_FIXTURE",
        "FINSIGHT_REPLAY",
        "FINSIGHT_LIVE_LOCAL",
        "MOCK_AGENT_SANDBOX",
        "LIVE_MODEL_API",
    ] = "OFFLINE_FIXTURE"
    max_cases: int | None = Field(default=None, ge=1, le=500)
    budget: RunBudgetSchema = Field(default_factory=RunBudgetSchema)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)


class RunSummaryMetrics(BaseModel):
    total_cases: int
    pending_cases: int
    running_cases: int
    passed_cases: int
    failed_cases: int
    review_required_cases: int
    interrupted_cases: int
    provider_blocked_cases: int
    skipped_cases: int
    cancelled_cases: int
    critical_failed_assertions: int
    evaluation_coverage: float | None
    decided_case_pass_rate: float | None
    overall_pass_rate: float | None
    avg_latency_ms: float | None


class RunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    target_version_id: str
    dataset_version_id: str
    evaluator_config_id: str
    mode: str
    status: RunStatus
    target_config_hash: str
    dataset_sha256: str
    evaluator_sha256: str
    idempotency_key: str | None
    budget_json: dict[str, Any]
    created_by: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    cancel_requested_at: datetime | None
    summary: RunSummaryMetrics | None = None


class AttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_run_id: str
    attempt_number: int
    status: str
    sanitized_output: dict[str, Any] | None
    sanitized_trace: list[dict[str, Any]] | None
    error_code: str | None
    latency_ms: int | None
    usage_json: dict[str, Any] | None
    started_at: datetime
    completed_at: datetime | None


class AssertionResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_run_id: str
    attempt_id: str
    rule_key: str
    rule_type: str
    severity: str
    verdict: str
    expected_json: Any
    observed_json: Any
    evidence_reference: str | None
    reason: str
    created_at: datetime


class CaseRunResponse(BaseModel):
    id: str
    run_id: str
    test_case_id: str
    case_key: str
    category: str
    severity: str
    status: CaseRunStatus
    final_attempt_id: str | None
    started_at: datetime | None
    completed_at: datetime | None


class CaseRunDetailResponse(CaseRunResponse):
    input_json: dict[str, Any]
    expectation_json: dict[str, Any]
    latest_attempt: AttemptResponse | None = None
    assertions: list[AssertionResultResponse] = Field(default_factory=list)
    root_cause_findings: list[dict[str, str]] = Field(default_factory=list)


class RunEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    case_run_id: str | None
    event_type: str
    sanitized_payload: dict[str, Any] | None
    created_at: datetime
