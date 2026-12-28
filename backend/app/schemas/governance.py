"""Pydantic schemas for Phase 5 comparisons, release policies, reviews, decisions, and reports."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.governance import (
    GateRecommendation,
    RegressionClassification,
    ReviewDecision,
    SignOffStatus,
)


class ComparisonCreateRequest(BaseModel):
    baseline_run_id: str = Field(..., min_length=1, max_length=36)
    candidate_run_id: str = Field(..., min_length=1, max_length=36)


class ComparisonResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    comparison_id: str
    test_case_id: str
    baseline_case_run_id: str | None
    candidate_case_run_id: str | None
    baseline_status: str | None
    candidate_status: str | None
    classification: RegressionClassification
    criticality: str
    sanitized_evidence_difference: dict[str, Any]


class ComparisonResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    baseline_run_id: str
    candidate_run_id: str
    algorithm_version: str
    immutable_summary_json: dict[str, Any]
    created_by: str | None
    created_at: datetime


class ReleasePolicyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    min_evaluation_coverage: float = Field(default=1.0, ge=0.0, le=1.0)
    min_decided_pass_rate: float = Field(default=0.9, ge=0.0, le=1.0)
    max_regressions: int = Field(default=0, ge=0, le=500)
    block_on_critical_failure: bool = True
    block_on_missing_critical_evidence: bool = True
    require_human_review_for_unresolved: bool = True
    require_release_sign_off: bool = True

    @field_validator("block_on_critical_failure", "block_on_missing_critical_evidence")
    @classmethod
    def enforce_mandatory_gates(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Mandatory critical safety and evidence gates cannot be disabled.")
        return value


class ReleasePolicyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    name: str
    version_number: int
    min_evaluation_coverage: float
    min_decided_pass_rate: float
    max_regressions: int
    block_on_critical_failure: bool
    block_on_missing_critical_evidence: bool
    require_human_review_for_unresolved: bool
    require_release_sign_off: bool
    sha256: str
    created_by: str | None
    created_at: datetime


class ReviewCreateRequest(BaseModel):
    decision: ReviewDecision
    reason: str = Field(..., min_length=3, max_length=2000)
    evidence_reference: str | None = Field(default=None, max_length=255)
    expected_review_version: int = Field(default=0, ge=0)


class ReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    case_run_id: str
    reviewer_id: str | None
    review_version: int
    decision: ReviewDecision
    reason: str
    evidence_reference: str | None
    created_at: datetime


class ReleaseDecisionCreateRequest(BaseModel):
    release_policy_id: str = Field(..., min_length=1, max_length=36)


class ReleaseSignOffRequest(BaseModel):
    sign_off_status: Literal["APPROVED", "REJECTED"]
    reason: str = Field(..., min_length=3, max_length=2000)


class ReleaseDecisionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    comparison_id: str
    release_policy_id: str
    recommendation: GateRecommendation
    reasons_json: list[dict[str, Any]]
    review_snapshot_hash: str
    sign_off_status: SignOffStatus
    signed_off_by: str | None
    sign_off_reason: str | None
    signed_off_at: datetime | None
    created_by: str | None
    created_at: datetime


class ReportCreateRequest(BaseModel):
    format: Literal["json", "html"] = "json"
    release_decision_id: str | None = Field(default=None, max_length=36)


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    comparison_id: str
    release_decision_id: str | None
    format: str
    content_hash: str
    snapshot_json: dict[str, Any]
    created_by: str | None
    created_at: datetime
