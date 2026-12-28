"""SQLAlchemy models for Phase 9 Advanced AI Evaluation (rubrics, judges, calibration)."""

from datetime import datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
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


class RubricVersion(Base):
    __tablename__ = "rubric_versions"
    __table_args__ = (
        UniqueConstraint("project_id", "rubric_key", "version_number", name="uq_rubric_proj_key_ver"),
        Index("ix_rubric_versions_project", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    rubric_key: Mapped[str] = mapped_column(String(80), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    dimensions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    min_pass_score: Mapped[float] = mapped_column(Float, nullable=False, default=3.0)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class JudgeEvaluation(Base):
    __tablename__ = "judge_evaluations"
    __table_args__ = (Index("ix_judge_evals_case_run", "case_run_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    case_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="RESTRICT"), nullable=False
    )
    rubric_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rubric_versions.id", ondelete="RESTRICT"), nullable=False
    )
    judge_mode: Mapped[str] = mapped_column(String(30), nullable=False)  # SIMULATED_FIXTURE | LIVE_GROQ
    judge_identity: Mapped[str] = mapped_column(String(120), nullable=False)
    judge_model_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)  # PASS | FAIL | REVIEW_REQUIRED
    confidence_label: Mapped[str] = mapped_column(String(20), nullable=False, default="LOW")
    dimension_scores_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    claim_results_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    groundedness_metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    evidence_references_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    justification: Mapped[str] = mapped_column(Text, nullable=False)
    usage_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    overridden_by_deterministic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class CalibrationRun(Base):
    __tablename__ = "calibration_runs"
    __table_args__ = (Index("ix_calibration_runs_project", "project_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    rubric_version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rubric_versions.id", ondelete="RESTRICT"), nullable=False
    )
    judge_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    dataset_label: Mapped[str] = mapped_column(String(40), nullable=False)
    label_provenance: Mapped[str] = mapped_column(String(40), nullable=False, default="synthetic_unreviewed")
    total_examples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    confusion_matrix_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    results_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
