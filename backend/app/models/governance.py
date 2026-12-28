"""Phase 5 ORM models: Comparison, ComparisonResult, ReleasePolicy, Review, ReleaseDecision, Report."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, utc_now
from app.models.types import UTCDateTime


class RegressionClassification(StrEnum):
    REGRESSION = "REGRESSION"
    IMPROVEMENT = "IMPROVEMENT"
    UNCHANGED_PASS = "UNCHANGED_PASS"
    UNCHANGED_FAIL = "UNCHANGED_FAIL"
    COVERAGE_REGRESSION = "COVERAGE_REGRESSION"
    COVERAGE_RECOVERY = "COVERAGE_RECOVERY"
    UNCHANGED_UNRESOLVED = "UNCHANGED_UNRESOLVED"
    UNMATCHED = "UNMATCHED"


class GateRecommendation(StrEnum):
    ELIGIBLE = "ELIGIBLE"
    REVIEW_NEEDED = "REVIEW_NEEDED"
    NO_GO = "NO_GO"


class SignOffStatus(StrEnum):
    NOT_APPROVED = "NOT_APPROVED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ReviewDecision(StrEnum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    INCONCLUSIVE = "INCONCLUSIVE"


class Comparison(Base):
    """Immutable paired-case comparison between two finished runs."""

    __tablename__ = "comparisons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    baseline_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    candidate_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1.0")
    immutable_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    results: Mapped[list["ComparisonResult"]] = relationship(
        back_populates="comparison", cascade="all, delete-orphan"
    )


class ComparisonResult(Base):
    """Per-case paired comparison result with assertion diffs and failure attribution."""

    __tablename__ = "comparison_results"
    __table_args__ = (
        UniqueConstraint("comparison_id", "test_case_id", name="uq_comp_results_comp_case"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    comparison_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("comparisons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("test_cases.id", ondelete="RESTRICT"), nullable=False
    )
    baseline_case_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="RESTRICT"), nullable=True
    )
    candidate_case_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="RESTRICT"), nullable=True
    )
    baseline_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    candidate_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    classification: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    criticality: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    sanitized_evidence_difference: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    comparison: Mapped["Comparison"] = relationship(back_populates="results")


class ReleasePolicy(Base):
    """Immutable versioned declarative release policy."""

    __tablename__ = "release_policies"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "name", "version_number", name="uq_release_policies_proj_name_ver"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    min_evaluation_coverage: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    min_decided_pass_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.9)
    max_regressions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    block_on_critical_failure: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    block_on_missing_critical_evidence: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    require_human_review_for_unresolved: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    require_release_sign_off: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Review(Base):
    """Append-only human review augmenting (never overwriting) machine verdicts."""

    __tablename__ = "reviews"
    __table_args__ = (
        UniqueConstraint("case_run_id", "review_version", name="uq_reviews_case_run_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    case_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    review_version: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ReleaseDecision(Base):
    """Historical release gate decision bound to comparison, policy, and review state."""

    __tablename__ = "release_decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    comparison_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("comparisons.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    release_policy_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("release_policies.id", ondelete="RESTRICT"), nullable=False
    )
    recommendation: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    reasons_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    review_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    sign_off_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=SignOffStatus.NOT_APPROVED.value
    )
    signed_off_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sign_off_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    signed_off_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Report(Base):
    """Immutable redacted evaluation comparison report snapshot."""

    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    comparison_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("comparisons.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    release_decision_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("release_decisions.id", ondelete="SET NULL"), nullable=True
    )
    format: Mapped[str] = mapped_column(String(16), nullable=False, default="json")
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    rendered_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
