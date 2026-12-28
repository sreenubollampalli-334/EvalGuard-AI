"""Pydantic schemas for Phase 10 model rate cards, budget preview, and usage/latency analytics."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ExecutionCostMode = Literal["OFFLINE_SIMULATION", "VERIFIED_FREE_QUOTA", "PAID_LIVE"]
RateCardVerificationStatus = Literal["SYNTHETIC_TEST", "UNVERIFIED", "VERIFIED_PROVIDER"]


class RateCardCreateRequest(BaseModel):
    provider: str = Field(..., min_length=2, max_length=40)
    model_id: str = Field(..., min_length=2, max_length=120)
    currency: str = Field(default="USD", min_length=3, max_length=10)
    input_price_per_million: Decimal | None = Field(default=None, ge=0)
    output_price_per_million: Decimal | None = Field(default=None, ge=0)
    pricing_source: str = Field(..., min_length=3, max_length=255)
    verification_status: RateCardVerificationStatus = "UNVERIFIED"
    verified_on: date | None = None
    effective_version: str = Field(default="v1", min_length=1, max_length=40)

    @model_validator(mode="after")
    def _validate_verification_provenance(self) -> "RateCardCreateRequest":
        if self.verification_status == "VERIFIED_PROVIDER" and self.verified_on is None:
            raise ValueError("verified_on date is required when verification_status is VERIFIED_PROVIDER.")
        return self


class RateCardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    provider: str
    model_id: str
    currency: str
    input_price_per_million: Decimal | None
    output_price_per_million: Decimal | None
    pricing_source: str
    verification_status: str
    verified_on: date | None
    effective_version: str
    created_by: str | None
    created_at: datetime


class BudgetPreviewRequest(BaseModel):
    planned_cases: int = Field(..., ge=1, le=500)
    planned_judge_calls: int = Field(default=0, ge=0, le=500)
    estimated_input_tokens_per_call: int = Field(default=400, ge=0, le=100000)
    estimated_output_tokens_per_call: int = Field(default=200, ge=0, le=100000)
    rate_card_id: str | None = Field(default=None, max_length=36)
    execution_mode: ExecutionCostMode = "PAID_LIVE"
    # Deprecated compatibility field: never trusted to bypass PAID_LIVE enforcement.
    is_live_paid: bool | None = None


class BudgetPreviewResponse(BaseModel):
    allowed: bool
    violations: list[str]
    execution_mode: ExecutionCostMode
    is_simulation: bool
    enforcement_note: str
    planned_model_calls: int
    planned_judge_calls: int
    estimated_input_tokens: int
    estimated_output_tokens: int
    estimated_cost_usd: str | None
    cost_status: str
    limits: dict[str, Any]


class LiveStatusResponse(BaseModel):
    enable_live_eval: bool
    enable_live_judge: bool
    enable_finsight_live: bool
    groq_configured: bool
    groq_model: str | None
    gemini_configured: bool
    max_live_model_calls: int
    max_run_cost_usd: str
    request_timeout_seconds: int
