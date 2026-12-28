"""Phase 10 hardening migration: rate card provenance and UsageRecord attempt/call idempotency."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_phase10_hardening"
down_revision: str | None = "0008_phase10_live_analytics"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("model_rate_cards", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "verification_status",
                sa.String(length=30),
                nullable=False,
                server_default="UNVERIFIED",
            )
        )
        batch_op.alter_column(
            "verified_on",
            existing_type=sa.Date(),
            nullable=True,
        )

    with op.batch_alter_table("usage_records", schema=None) as batch_op:
        batch_op.add_column(sa.Column("attempt_id", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("call_id", sa.String(length=120), nullable=True))
        batch_op.create_foreign_key(
            "fk_usage_records_attempt_id",
            "attempts",
            ["attempt_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_unique_constraint(
            "uq_usage_records_run_call",
            ["run_id", "call_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("usage_records", schema=None) as batch_op:
        batch_op.drop_constraint("uq_usage_records_run_call", type_="unique")
        batch_op.drop_constraint("fk_usage_records_attempt_id", type_="foreignkey")
        batch_op.drop_column("call_id")
        batch_op.drop_column("attempt_id")

    with op.batch_alter_table("model_rate_cards", schema=None) as batch_op:
        batch_op.alter_column(
            "verified_on",
            existing_type=sa.Date(),
            nullable=False,
        )
        batch_op.drop_column("verification_status")
