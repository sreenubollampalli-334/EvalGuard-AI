"""Pydantic schemas for Phase 9 rubrics, judge evaluations, and calibration runs."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RubricDimension(BaseModel):
    key: str = Field(..., min_length=1, max_length=60)
    label: str = Field(..., min_length=1, max_length=120)
    description: str = Field(..., min_length=1, max_length=500)
    scale_min: int = 0
    scale_max: int = 4


class RubricCreateRequest(BaseModel):
    rubric_key: str = Field(..., min_length=2, max_length=80)
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    dimensions: list[RubricDimension] = Field(..., min_length=1, max_length=12)
    min_pass_score: float = Field(default=3.0, ge=0.0, le=4.0)


class RubricResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    rubric_key: str
    version_number: int
    name: str
    description: str | None
    dimensions_json: list[dict[str, Any]]
    min_pass_score: float
    sha256: str
    created_by: str | None
    created_at: datetime


class JudgeEvaluateRequest(BaseModel):
    rubric_version_id: str = Field(..., min_length=1, max_length=36)
    judge_mode: Literal["SIMULATED_FIXTURE", "LIVE_GROQ"] = "SIMULATED_FIXTURE"
    question: str = Field(default="", max_length=2000)
    response_text: str = Field(default="", max_length=8000)
    retrieved_evidence: dict[str, str] = Field(default_factory=dict)
    claims: list[dict[str, Any]] = Field(default_factory=list)


class JudgeEvaluationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    run_id: str
    case_run_id: str
    rubric_version_id: str
    judge_mode: str
    judge_identity: str
    judge_model_id: str | None
    verdict: str
    confidence_label: str
    dimension_scores_json: dict[str, Any]
    claim_results_json: list[dict[str, Any]]
    groundedness_metrics_json: dict[str, Any]
    evidence_references_json: list[str]
    justification: str
    usage_json: dict[str, Any] | None
    latency_ms: int
    error_code: str | None
    overridden_by_deterministic: bool
    created_at: datetime


class CalibrationRunCreateRequest(BaseModel):
    rubric_version_id: str = Field(..., min_length=1, max_length=36)
    judge_mode: Literal["SIMULATED_FIXTURE", "LIVE_GROQ"] = "SIMULATED_FIXTURE"
    dataset_label: Literal["CALIBRATION_DEV", "HELD_OUT"] = "CALIBRATION_DEV"


class CalibrationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    rubric_version_id: str
    judge_mode: str
    dataset_label: str
    label_provenance: str
    total_examples: int
    metrics_json: dict[str, Any]
    confusion_matrix_json: dict[str, Any]
    results_json: list[dict[str, Any]]
    created_by: str | None
    created_at: datetime
