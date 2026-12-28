"""Phase 8 hardening migration: add is_control column to mutation_specs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_phase8_controls"
down_revision: str | None = "0005_phase8_mutation_consistency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "mutation_specs",
        sa.Column("is_control", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    op.drop_column("mutation_specs", "is_control")
