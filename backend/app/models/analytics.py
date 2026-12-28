"""SQLAlchemy models for Phase 10 live provider rate cards and usage/cost accounting."""

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, utc_now


def _uuid() -> str:
    return str(uuid4())


class ModelRateCard(Base):
    __tablename__ = "model_rate_cards"
    __table_args__ = (Index("ix_rate_cards_project_model", "project_id", "provider", "model_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    input_price_per_million: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    output_price_per_million: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    pricing_source: Mapped[str] = mapped_column(String(255), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="UNVERIFIED"
    )  # SYNTHETIC_TEST | UNVERIFIED | VERIFIED_PROVIDER
    verified_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_version: Mapped[str] = mapped_column(String(40), nullable=False, default="v1")
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class UsageRecord(Base):
    __tablename__ = "usage_records"
    __table_args__ = (
        Index("ix_usage_records_project", "project_id"),
        Index("ix_usage_records_run", "run_id"),
        UniqueConstraint("run_id", "call_id", name="uq_usage_records_run_call"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("runs.id", ondelete="RESTRICT"), nullable=False
    )
    case_run_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("case_runs.id", ondelete="RESTRICT"), nullable=True
    )
    attempt_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("attempts.id", ondelete="SET NULL"), nullable=True
    )
    call_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # TARGET | JUDGE
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    requested_model_id: Mapped[str] = mapped_column(String(120), nullable=False)
    returned_model_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8), nullable=True)
    cost_status: Mapped[str] = mapped_column(String(30), nullable=False, default="MISSING_USAGE")
    rate_card_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("model_rate_cards.id", ondelete="SET NULL"), nullable=True
    )
    provider_request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
