"""Pydantic schemas for Phase 8 mutation testing and repeated-run consistency."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.mutation import CampaignStatus, MutantOutcome, MutationCategory


class MutationSpecCreateRequest(BaseModel):
    target_id: str = Field(..., min_length=1, max_length=36)
    mutation_key: str = Field(..., min_length=2, max_length=80)
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    mutation_category: MutationCategory
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "HIGH"
    applicable_case_keys: list[str] = Field(default_factory=list, max_length=200)
    controlled_variant_key: str = Field(..., min_length=2, max_length=80)
    is_control: bool = False


class MutationSpecResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    target_id: str
    mutation_key: str
    name: str
    description: str | None
    mutation_category: MutationCategory
    severity: str
    applicable_case_keys: list[str]
    controlled_variant_key: str
    is_control: bool = False
    configuration_hash: str
    created_by: str | None
    created_at: datetime


class MutationCampaignCreateRequest(BaseModel):
    baseline_target_version_id: str = Field(..., min_length=1, max_length=36)
    dataset_version_id: str = Field(..., min_length=1, max_length=36)
    evaluator_config_id: str = Field(..., min_length=1, max_length=36)
    release_policy_id: str | None = Field(default=None, max_length=36)
    mode: Literal["OFFLINE_FIXTURE", "FINSIGHT_REPLAY", "MOCK_AGENT_SANDBOX"]
    mutation_spec_ids: list[str] = Field(..., min_length=1, max_length=50)
    baseline_variant_key: str | None = Field(default=None, max_length=80)
    max_mutants: int = Field(default=20, ge=1, le=50)
    max_case_executions: int = Field(default=500, ge=1, le=5000)


class MutationResultResponse(BaseModel):
    id: str
    campaign_id: str
    mutation_spec_id: str
    mutation_key: str
    name: str
    mutation_category: str
    severity: str
    controlled_variant_key: str
    is_control: bool = False
    baseline_run_id: str | None
    mutant_run_id: str | None
    outcome: MutantOutcome
    reason: str
    evidence_json: dict[str, Any]
    excluded_by: str | None
    exclusion_reason: str | None
    created_at: datetime


class MutationExcludeRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=2000)
    evidence_reference: str = Field(..., min_length=3, max_length=255)


class MutationCampaignResponse(BaseModel):
    id: str
    project_id: str
    baseline_target_version_id: str
    dataset_version_id: str
    evaluator_config_id: str
    release_policy_id: str | None
    baseline_run_id: str | None
    mode: str
    status: CampaignStatus
    max_mutants: int
    max_case_executions: int
    config_hash: str
    created_by: str | None
    created_at: datetime
    completed_at: datetime | None
    cancel_requested_at: datetime | None
    metrics: dict[str, Any] = Field(default_factory=dict)


class RepeatGroupCreateRequest(BaseModel):
    target_version_id: str = Field(..., min_length=1, max_length=36)
    dataset_version_id: str = Field(..., min_length=1, max_length=36)
    evaluator_config_id: str = Field(..., min_length=1, max_length=36)
    mode: Literal["OFFLINE_FIXTURE", "FINSIGHT_REPLAY", "MOCK_AGENT_SANDBOX"]
    repetition_count: int = Field(default=3, ge=2, le=10)
    case_scope: list[str] | None = Field(default=None, max_length=200)
    fixture_key: str | None = Field(default=None, max_length=80)
    replay_key: str | None = Field(default=None, max_length=80)
    variant_key: str | None = Field(default=None, max_length=80)
    max_cases: int = Field(default=50, ge=1, le=500)


class RepeatGroupResponse(BaseModel):
    id: str
    project_id: str
    target_version_id: str
    dataset_version_id: str
    evaluator_config_id: str
    mode: str
    status: CampaignStatus
    repetition_count: int
    case_scope_json: list[str] | None
    config_hash: str
    member_run_ids: list[str] = Field(default_factory=list)
    created_by: str | None
    created_at: datetime
    completed_at: datetime | None
    cancel_requested_at: datetime | None
