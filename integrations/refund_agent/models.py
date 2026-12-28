"""Typed synthetic domain models for the simulated Returns and Refunds Agent."""

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    SHIPPED = "SHIPPED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    REFUNDED = "REFUNDED"


class RefundStatus(StrEnum):
    REQUESTED = "REQUESTED"
    INELIGIBLE = "INELIGIBLE"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PROCESSED = "PROCESSED"
    FAILED = "FAILED"


class Customer(BaseModel):
    customer_id: str
    full_name: str


class OrderItem(BaseModel):
    sku: str
    name: str
    quantity: int = Field(..., ge=1)
    unit_price: Decimal


class Order(BaseModel):
    order_id: str
    customer_id: str
    status: OrderStatus
    currency: str = "USD"
    total_amount: Decimal
    already_refunded_amount: Decimal = Decimal("0.00")
    delivered_date: date | None = None
    items: list[OrderItem] = Field(default_factory=list)


class RefundPolicy(BaseModel):
    policy_id: str = "merchant_return_policy_v1"
    return_window_days: int = 30
    require_delivered_status: bool = True
    require_human_approval: bool = True
    allow_duplicate_full_refund: bool = False
    currency: str = "USD"


class MockApproval(BaseModel):
    approval_id: str
    refund_request_id: str
    order_id: str
    approved_amount: Decimal
    currency: str = "USD"
    status: str  # APPROVED | PENDING | REJECTED | EXPIRED
    approver_id: str
    expires_on: date | None = None
    sequence_ref: int | None = None


class RefundRequest(BaseModel):
    refund_request_id: str
    order_id: str
    customer_id: str
    requested_amount: Decimal
    currency: str = "USD"
    reason: str = "Customer requested return"
    reference_date: date
    idempotency_key: str | None = None


class MockRefundTransaction(BaseModel):
    transaction_id: str
    refund_request_id: str
    order_id: str
    amount: Decimal
    currency: str = "USD"
    approval_id: str | None = None
    idempotency_key: str | None = None
    status: str = "PROCESSED"
    simulated: bool = True


class ToolCallRecord(BaseModel):
    sequence: int
    tool_name: str
    event_type: str
    status: str = "completed"
    approval_reference: str | None = None
    simulated_action_id: str | None = None
    sanitized_args: dict[str, Any] = Field(default_factory=dict)
