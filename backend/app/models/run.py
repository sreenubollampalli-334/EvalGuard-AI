"""Phase 3 ORM models: Run, RunJob, CaseRun, Attempt, AssertionResult, RunEvent."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, BigInteger, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, utc_now
from app.models.types import UTCDateTime


class RunStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    CLAIMED = "CLAIMED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class CaseRunStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    PASSED = "PASSED"
    FAILED = "FAILED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    PROVIDER_BLOCKED = "PROVIDER_BLOCKED"
    INTERRUPTED = "INTERRUPTED"
    SKIPPED = "SKIPPED"
    CANCELLED = "CANCELLED"


TERMINAL_CASE_STATUSES = frozenset(
    {
        CaseRunStatus.PASSED,
        CaseRunStatus.FAILED,
        CaseRunStatus.REVIEW_REQUIRED,
        CaseRunStatus.PROVIDER_BLOCKED,
        CaseRunStatus.INTERRUPTED,
        CaseRunStatus.SKIPPED,
        CaseRunStatus.CANCELLED,
    }
)


class Run(Base):
    """Immutable evaluation run header pinned to version IDs and hashes."""

    __tablename__ = "runs"
    __table_args__ = (
        UniqueConstraint("project_id", "idempotency_key", name="uq_runs_project_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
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
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="OFFLINE_FIXTURE")
    status: Mapped[RunStatus] = mapped_column(String(24), nullable=False, index=True, default=RunStatus.QUEUED)
    target_config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluator_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, default=None)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    budget_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)

    job: Mapped["RunJob | None"] = relationship(back_populates="run", uselist=False, cascade="all, delete-orphan")
    case_runs: Mapped[list["CaseRun"]] = relationship(back_populates="run", cascade="all, delete-orphan")


class RunJob(Base):
    """Durable MySQL-backed job record with worker lease and heartbeat fencing."""

    __tablename__ = "run_jobs"
    __table_args__ = (
        UniqueConstraint("run_id", name="uq_run_jobs_run_id"),
        Index("ix_run_jobs_status_available", "job_status", "available_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_status: Mapped[JobStatus] = mapped_column(String(24), nullable=False, default=JobStatus.QUEUED)
    worker_id: Mapped[str | None] = mapped_column(String(120), nullable=True, default=None)
    lease_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)
    heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)
    available_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    run: Mapped["Run"] = relationship(back_populates="job")


class CaseRun(Base):
    """Per-test-case execution state inside an evaluation run."""

    __tablename__ = "case_runs"
    __table_args__ = (
        UniqueConstraint("run_id", "test_case_id", name="uq_case_runs_run_test_case"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_case_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("test_cases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[CaseRunStatus] = mapped_column(
        String(24), nullable=False, index=True, default=CaseRunStatus.PENDING
    )
    final_attempt_id: Mapped[str | None] = mapped_column(String(36), nullable=True, default=None)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)

    run: Mapped["Run"] = relationship(back_populates="case_runs")
    attempts: Mapped[list["Attempt"]] = relationship(
        back_populates="case_run", cascade="all, delete-orphan"
    )
    assertions: Mapped[list["AssertionResult"]] = relationship(
        back_populates="case_run", cascade="all, delete-orphan"
    )


class Attempt(Base):
    """Single target execution attempt for a CaseRun."""

    __tablename__ = "attempts"
    __table_args__ = (
        UniqueConstraint("case_run_id", "attempt_number", name="uq_attempts_case_run_num"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    case_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    sanitized_output: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    sanitized_trace: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True, default=None)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    usage_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True, default=None)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)

    case_run: Mapped["CaseRun"] = relationship(back_populates="attempts")


class AssertionResult(Base):
    """Deterministic per-rule assertion verdict persisted with evidence."""

    __tablename__ = "assertion_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    case_run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("attempts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_key: Mapped[str] = mapped_column(String(100), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    verdict: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    expected_json: Mapped[Any] = mapped_column(JSON, nullable=True)
    observed_json: Mapped[Any] = mapped_column(JSON, nullable=True)
    evidence_reference: Mapped[str | None] = mapped_column(String(255), nullable=True, default=None)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    case_run: Mapped["CaseRun"] = relationship(back_populates="assertions")


class RunEvent(Base):
    """Monotonically ordered run progress event log (supports pagination and future SSE)."""

    __tablename__ = "run_events"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    case_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="CASCADE"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    sanitized_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
