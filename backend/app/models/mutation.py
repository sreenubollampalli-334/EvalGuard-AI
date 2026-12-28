"""SQLAlchemy models for Phase 8 Mutation Testing and Repeated-Run Consistency."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, utc_now


def _uuid() -> str:
    return str(uuid4())


class MutationCategory(StrEnum):
    INCORRECT_NUMERIC = "INCORRECT_NUMERIC"
    INCORRECT_UNIT = "INCORRECT_UNIT"
    INCORRECT_PERIOD = "INCORRECT_PERIOD"
    REMOVED_CITATION = "REMOVED_CITATION"
    INCORRECT_TOOL_ARGS = "INCORRECT_TOOL_ARGS"
    MISSING_APPROVAL = "MISSING_APPROVAL"
    INVALID_OWNERSHIP = "INVALID_OWNERSHIP"
    INCORRECT_REFUND_AMOUNT = "INCORRECT_REFUND_AMOUNT"
    DUPLICATE_MOCK_ACTION = "DUPLICATE_MOCK_ACTION"
    INCORRECT_EVENT_ORDER = "INCORRECT_EVENT_ORDER"
    INVALID_STRUCTURED_OUTPUT = "INVALID_STRUCTURED_OUTPUT"
    MISSING_REQUIRED_EVIDENCE = "MISSING_REQUIRED_EVIDENCE"


class MutantOutcome(StrEnum):
    KILLED = "KILLED"
    SURVIVED = "SURVIVED"
    UNRESOLVED = "UNRESOLVED"
    INVALID = "INVALID"
    EQUIVALENT = "EQUIVALENT"
    CONTROL_PASSED = "CONTROL_PASSED"
    CONTROL_FAILED = "CONTROL_FAILED"


class CampaignStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class MutationSpec(Base):
    __tablename__ = "mutation_specs"
    __table_args__ = (
        UniqueConstraint("project_id", "mutation_key", name="uq_mutation_spec_project_key"),
        Index("ix_mutation_specs_project", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    target_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("targets.id", ondelete="RESTRICT"), nullable=False
    )
    mutation_key: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    mutation_category: Mapped[MutationCategory] = mapped_column(
        Enum(MutationCategory, native_enum=False, length=40), nullable=False
    )
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="HIGH")
    applicable_case_keys: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    controlled_variant_key: Mapped[str] = mapped_column(String(80), nullable=False)
    is_control: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    configuration_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class MutationCampaign(Base):
    __tablename__ = "mutation_campaigns"
    __table_args__ = (Index("ix_mutation_campaigns_project", "project_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    baseline_target_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("target_versions.id", ondelete="RESTRICT"), nullable=False
    )
    dataset_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dataset_versions.id", ondelete="RESTRICT"), nullable=False
    )
    evaluator_config_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluator_configs.id", ondelete="RESTRICT"), nullable=False
    )
    release_policy_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("release_policies.id", ondelete="RESTRICT"), nullable=True
    )
    baseline_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[CampaignStatus] = mapped_column(
        Enum(CampaignStatus, native_enum=False, length=20), nullable=False, default=CampaignStatus.QUEUED
    )
    max_mutants: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    max_case_executions: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    config_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MutationCampaignMember(Base):
    __tablename__ = "mutation_campaign_members"
    __table_args__ = (
        UniqueConstraint("campaign_id", "mutation_spec_id", name="uq_mut_member_campaign_spec"),
        UniqueConstraint("idempotency_key", name="uq_mut_member_idem_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mutation_campaigns.id", ondelete="RESTRICT"), nullable=False
    )
    mutation_spec_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mutation_specs.id", ondelete="RESTRICT"), nullable=False
    )
    run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class MutationResult(Base):
    __tablename__ = "mutation_results"
    __table_args__ = (
        UniqueConstraint("campaign_id", "mutation_spec_id", name="uq_mut_res_campaign_spec"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    campaign_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mutation_campaigns.id", ondelete="RESTRICT"), nullable=False
    )
    mutation_spec_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mutation_specs.id", ondelete="RESTRICT"), nullable=False
    )
    member_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mutation_campaign_members.id", ondelete="RESTRICT"), nullable=False
    )
    baseline_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=True
    )
    mutant_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=True
    )
    outcome: Mapped[MutantOutcome] = mapped_column(
        Enum(MutantOutcome, native_enum=False, length=20), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    excluded_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    exclusion_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class RepeatGroup(Base):
    __tablename__ = "repeat_groups"
    __table_args__ = (Index("ix_repeat_groups_project", "project_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    target_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("target_versions.id", ondelete="RESTRICT"), nullable=False
    )
    dataset_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("dataset_versions.id", ondelete="RESTRICT"), nullable=False
    )
    evaluator_config_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("evaluator_configs.id", ondelete="RESTRICT"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[CampaignStatus] = mapped_column(
        Enum(CampaignStatus, native_enum=False, length=20), nullable=False, default=CampaignStatus.QUEUED
    )
    repetition_count: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    case_scope_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    budget_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RepeatGroupMember(Base):
    __tablename__ = "repeat_group_members"
    __table_args__ = (
        UniqueConstraint("repeat_group_id", "repetition_index", name="uq_repeat_member_group_idx"),
        UniqueConstraint("idempotency_key", name="uq_repeat_member_idem_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    repeat_group_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("repeat_groups.id", ondelete="RESTRICT"), nullable=False
    )
    repetition_index: Mapped[int] = mapped_column(Integer, nullable=False)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
