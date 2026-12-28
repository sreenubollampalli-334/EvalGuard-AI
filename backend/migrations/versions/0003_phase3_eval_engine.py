"""Phase 3 schema: runs, run_jobs, case_runs, attempts, assertion_results, run_events.

Revision ID: 0003_phase3_eval_engine
Revises: 0002_phase2_targets_datasets
Create Date: 2026-12-28 05:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0003_phase3_eval_engine"
down_revision: str | Sequence[str] | None = "0002_phase2_targets_datasets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _utc_dt() -> sa.types.TypeEngine:
    return sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql")


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("target_version_id", sa.String(length=36), nullable=False),
        sa.Column("dataset_version_id", sa.String(length=36), nullable=False),
        sa.Column("evaluator_config_id", sa.String(length=36), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("target_config_hash", sa.String(length=64), nullable=False),
        sa.Column("dataset_sha256", sa.String(length=64), nullable=False),
        sa.Column("evaluator_sha256", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("budget_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.Column("started_at", _utc_dt(), nullable=True),
        sa.Column("completed_at", _utc_dt(), nullable=True),
        sa.Column("cancel_requested_at", _utc_dt(), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_runs_created_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["dataset_version_id"], ["dataset_versions.id"], name="fk_runs_dataset_version_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["evaluator_config_id"], ["evaluator_configs.id"], name="fk_runs_evaluator_config_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_runs_project_id_projects", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_version_id"], ["target_versions.id"], name="fk_runs_target_version_id", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_runs"),
        sa.UniqueConstraint("project_id", "idempotency_key", name="uq_runs_project_idempotency"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_runs_project_id", "runs", ["project_id"], unique=False)
    op.create_index("ix_runs_status", "runs", ["status"], unique=False)

    op.create_table(
        "run_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("job_status", sa.String(length=24), nullable=False),
        sa.Column("worker_id", sa.String(length=120), nullable=True),
        sa.Column("lease_expires_at", _utc_dt(), nullable=True),
        sa.Column("heartbeat_at", _utc_dt(), nullable=True),
        sa.Column("available_at", _utc_dt(), nullable=False),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.Column("updated_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], name="fk_run_jobs_run_id_runs", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_run_jobs"),
        sa.UniqueConstraint("run_id", name="uq_run_jobs_run_id"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_run_jobs_run_id", "run_jobs", ["run_id"], unique=False)
    op.create_index("ix_run_jobs_status_available", "run_jobs", ["job_status", "available_at"], unique=False)

    op.create_table(
        "case_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("test_case_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("final_attempt_id", sa.String(length=36), nullable=True),
        sa.Column("started_at", _utc_dt(), nullable=True),
        sa.Column("completed_at", _utc_dt(), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], name="fk_case_runs_run_id_runs", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["test_case_id"], ["test_cases.id"], name="fk_case_runs_test_case_id", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_case_runs"),
        sa.UniqueConstraint("run_id", "test_case_id", name="uq_case_runs_run_test_case"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_case_runs_run_id", "case_runs", ["run_id"], unique=False)
    op.create_index("ix_case_runs_test_case_id", "case_runs", ["test_case_id"], unique=False)
    op.create_index("ix_case_runs_status", "case_runs", ["status"], unique=False)

    op.create_table(
        "attempts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("case_run_id", sa.String(length=36), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("sanitized_output", sa.JSON(), nullable=True),
        sa.Column("sanitized_trace", sa.JSON(), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("usage_json", sa.JSON(), nullable=True),
        sa.Column("started_at", _utc_dt(), nullable=False),
        sa.Column("completed_at", _utc_dt(), nullable=True),
        sa.ForeignKeyConstraint(["case_run_id"], ["case_runs.id"], name="fk_attempts_case_run_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_attempts"),
        sa.UniqueConstraint("case_run_id", "attempt_number", name="uq_attempts_case_run_num"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_attempts_case_run_id", "attempts", ["case_run_id"], unique=False)

    op.create_table(
        "assertion_results",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("case_run_id", sa.String(length=36), nullable=False),
        sa.Column("attempt_id", sa.String(length=36), nullable=False),
        sa.Column("rule_key", sa.String(length=100), nullable=False),
        sa.Column("rule_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("verdict", sa.String(length=24), nullable=False),
        sa.Column("expected_json", sa.JSON(), nullable=True),
        sa.Column("observed_json", sa.JSON(), nullable=True),
        sa.Column("evidence_reference", sa.String(length=255), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["attempt_id"], ["attempts.id"], name="fk_assertion_results_attempt_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["case_run_id"], ["case_runs.id"], name="fk_assertion_results_case_run_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_assertion_results"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_assertion_results_case_run_id", "assertion_results", ["case_run_id"], unique=False)
    op.create_index("ix_assertion_results_attempt_id", "assertion_results", ["attempt_id"], unique=False)
    op.create_index("ix_assertion_results_verdict", "assertion_results", ["verdict"], unique=False)

    op.create_table(
        "run_events",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("case_run_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("sanitized_payload", sa.JSON(), nullable=True),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["case_run_id"], ["case_runs.id"], name="fk_run_events_case_run_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], name="fk_run_events_run_id_runs", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_run_events"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_run_events_run_id", "run_events", ["run_id"], unique=False)
    op.create_index("ix_run_events_event_type", "run_events", ["event_type"], unique=False)


def downgrade() -> None:
    op.drop_table("run_events")
    op.drop_table("assertion_results")
    op.drop_table("attempts")
    op.drop_table("case_runs")
    op.drop_table("run_jobs")
    op.drop_table("runs")
