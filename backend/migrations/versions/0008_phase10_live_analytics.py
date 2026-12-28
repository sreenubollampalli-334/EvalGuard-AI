"""Phase 10 migration: model_rate_cards and usage_records."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_phase10_live_analytics"
down_revision: str | None = "0007_phase9_advanced_eval"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_rate_cards",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model_id", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=False),
        sa.Column("input_price_per_million", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("output_price_per_million", sa.Numeric(precision=12, scale=6), nullable=True),
        sa.Column("pricing_source", sa.String(length=255), nullable=False),
        sa.Column("verified_on", sa.Date(), nullable=False),
        sa.Column("effective_version", sa.String(length=40), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rate_cards_project_model", "model_rate_cards", ["project_id", "provider", "model_id"])

    op.create_table(
        "usage_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("case_run_id", sa.String(length=36), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("requested_model_id", sa.String(length=120), nullable=False),
        sa.Column("returned_model_id", sa.String(length=120), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Numeric(precision=14, scale=8), nullable=True),
        sa.Column("cost_status", sa.String(length=30), nullable=False),
        sa.Column("rate_card_id", sa.String(length=36), nullable=True),
        sa.Column("provider_request_id", sa.String(length=128), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["run_id"], ["runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["case_run_id"], ["case_runs.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["rate_card_id"], ["model_rate_cards.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_usage_records_project", "usage_records", ["project_id"])
    op.create_index("ix_usage_records_run", "usage_records", ["run_id"])


def downgrade() -> None:
    op.drop_table("usage_records")
    op.drop_table("model_rate_cards")
