"""Phase 5 schema: comparisons, comparison_results, release_policies, reviews, release_decisions, reports.

Revision ID: 0004_phase5_governance
Revises: 0003_phase3_eval_engine
Create Date: 2026-12-28 06:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0004_phase5_governance"
down_revision: str | Sequence[str] | None = "0003_phase3_eval_engine"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _utc_dt() -> sa.types.TypeEngine:
    return sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql")


def upgrade() -> None:
    op.create_table(
        "comparisons",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("baseline_run_id", sa.String(length=36), nullable=False),
        sa.Column("candidate_run_id", sa.String(length=36), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("immutable_summary_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["baseline_run_id"], ["runs.id"], name="fk_comparisons_baseline_run_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["candidate_run_id"], ["runs.id"], name="fk_comparisons_candidate_run_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_comparisons_created_by_users", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_comparisons_project_id_projects", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_comparisons"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_comparisons_project_id", "comparisons", ["project_id"], unique=False)
    op.create_index("ix_comparisons_baseline_run_id", "comparisons", ["baseline_run_id"], unique=False)
    op.create_index("ix_comparisons_candidate_run_id", "comparisons", ["candidate_run_id"], unique=False)

    op.create_table(
        "comparison_results",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("comparison_id", sa.String(length=36), nullable=False),
        sa.Column("test_case_id", sa.String(length=36), nullable=False),
        sa.Column("baseline_case_run_id", sa.String(length=36), nullable=True),
        sa.Column("candidate_case_run_id", sa.String(length=36), nullable=True),
        sa.Column("baseline_status", sa.String(length=24), nullable=True),
        sa.Column("candidate_status", sa.String(length=24), nullable=True),
        sa.Column("classification", sa.String(length=32), nullable=False),
        sa.Column("criticality", sa.String(length=16), nullable=False),
        sa.Column("sanitized_evidence_difference", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["baseline_case_run_id"], ["case_runs.id"], name="fk_comp_res_base_cr", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["candidate_case_run_id"], ["case_runs.id"], name="fk_comp_res_cand_cr", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["comparison_id"], ["comparisons.id"], name="fk_comp_res_comp_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["test_case_id"], ["test_cases.id"], name="fk_comp_res_test_case", ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name="pk_comparison_results"),
        sa.UniqueConstraint("comparison_id", "test_case_id", name="uq_comp_results_comp_case"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_comparison_results_comparison_id", "comparison_results", ["comparison_id"], unique=False)
    op.create_index("ix_comparison_results_classification", "comparison_results", ["classification"], unique=False)
    op.create_index("ix_comparison_results_criticality", "comparison_results", ["criticality"], unique=False)

    op.create_table(
        "release_policies",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("min_evaluation_coverage", sa.Float(), nullable=False),
        sa.Column("min_decided_pass_rate", sa.Float(), nullable=False),
        sa.Column("max_regressions", sa.Integer(), nullable=False),
        sa.Column("block_on_critical_failure", sa.Boolean(), nullable=False),
        sa.Column("block_on_missing_critical_evidence", sa.Boolean(), nullable=False),
        sa.Column("require_human_review_for_unresolved", sa.Boolean(), nullable=False),
        sa.Column("require_release_sign_off", sa.Boolean(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_rel_pol_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_rel_pol_project_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_release_policies"),
        sa.UniqueConstraint("project_id", "name", "version_number", name="uq_release_policies_proj_name_ver"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_release_policies_project_id", "release_policies", ["project_id"], unique=False)
    op.create_index("ix_release_policies_sha256", "release_policies", ["sha256"], unique=False)

    op.create_table(
        "reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("case_run_id", sa.String(length=36), nullable=False),
        sa.Column("reviewer_id", sa.String(length=36), nullable=True),
        sa.Column("review_version", sa.Integer(), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("evidence_reference", sa.String(length=255), nullable=True),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["case_run_id"], ["case_runs.id"], name="fk_reviews_case_run_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewer_id"], ["users.id"], name="fk_reviews_reviewer_id", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_reviews"),
        sa.UniqueConstraint("case_run_id", "review_version", name="uq_reviews_case_run_version"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_reviews_case_run_id", "reviews", ["case_run_id"], unique=False)

    op.create_table(
        "release_decisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("comparison_id", sa.String(length=36), nullable=False),
        sa.Column("release_policy_id", sa.String(length=36), nullable=False),
        sa.Column("recommendation", sa.String(length=24), nullable=False),
        sa.Column("reasons_json", sa.JSON(), nullable=False),
        sa.Column("review_snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column("sign_off_status", sa.String(length=24), nullable=False),
        sa.Column("signed_off_by", sa.String(length=36), nullable=True),
        sa.Column("sign_off_reason", sa.Text(), nullable=True),
        sa.Column("signed_off_at", _utc_dt(), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["comparison_id"], ["comparisons.id"], name="fk_rel_dec_comp_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_rel_dec_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_rel_dec_project_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["release_policy_id"], ["release_policies.id"], name="fk_rel_dec_policy_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["signed_off_by"], ["users.id"], name="fk_rel_dec_signed_off_by", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_release_decisions"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_release_decisions_project_id", "release_decisions", ["project_id"], unique=False)
    op.create_index("ix_release_decisions_comparison_id", "release_decisions", ["comparison_id"], unique=False)
    op.create_index("ix_release_decisions_recommendation", "release_decisions", ["recommendation"], unique=False)

    op.create_table(
        "reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("comparison_id", sa.String(length=36), nullable=False),
        sa.Column("release_decision_id", sa.String(length=36), nullable=True),
        sa.Column("format", sa.String(length=16), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("snapshot_json", sa.JSON(), nullable=False),
        sa.Column("rendered_html", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", _utc_dt(), nullable=False),
        sa.ForeignKeyConstraint(["comparison_id"], ["comparisons.id"], name="fk_reports_comp_id", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_reports_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], name="fk_reports_project_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["release_decision_id"], ["release_decisions.id"], name="fk_reports_rel_dec_id", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_reports"),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_unicode_ci",
    )
    op.create_index("ix_reports_project_id", "reports", ["project_id"], unique=False)
    op.create_index("ix_reports_comparison_id", "reports", ["comparison_id"], unique=False)
    op.create_index("ix_reports_content_hash", "reports", ["content_hash"], unique=False)


def downgrade() -> None:
    op.drop_table("reports")
    op.drop_table("release_decisions")
    op.drop_table("reviews")
    op.drop_table("release_policies")
    op.drop_table("comparison_results")
    op.drop_table("comparisons")
