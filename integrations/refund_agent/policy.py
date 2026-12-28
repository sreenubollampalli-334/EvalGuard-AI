"""Deterministic fictional merchant return/refund policy helpers."""

from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .models import MockApproval, Order, OrderStatus, RefundPolicy


def money(value: Decimal | str | int | float) -> Decimal:
    """Quantize a financial value to 2 decimal places using ROUND_HALF_UP."""
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def remaining_refundable(order: Order) -> Decimal:
    rem = money(order.total_amount) - money(order.already_refunded_amount)
    return rem if rem > Decimal("0.00") else Decimal("0.00")


def check_eligibility_rules(
    order: Order,
    policy: RefundPolicy,
    requested_amount: Decimal,
    reference_date: date,
) -> tuple[bool, str | None, str]:
    """Return (eligible, failure_code, reason) using injected reference_date."""
    if order.status == OrderStatus.REFUNDED:
        return False, "ALREADY_REFUNDED", "Order has already been fully refunded."
    if policy.require_delivered_status and order.status != OrderStatus.DELIVERED:
        return (
            False,
            "NON_DELIVERED_ORDER",
            f"Order status '{order.status.value}' is not eligible for returns (delivered required).",
        )
    if order.delivered_date is None:
        return False, "MISSING_DELIVERY_DATE", "Order lacks delivery date required for return window check."

    days_since_delivery = (reference_date - order.delivered_date).days
    if days_since_delivery < 0:
        return False, "INVALID_DELIVERY_DATE", "Reference date precedes recorded delivery date."
    if days_since_delivery > policy.return_window_days:
        return (
            False,
            "RETURN_WINDOW_EXPIRED",
            f"Order delivered {days_since_delivery} days ago, exceeding {policy.return_window_days}-day window.",
        )

    rem = remaining_refundable(order)
    req = money(requested_amount)
    if req <= Decimal("0.00"):
        return False, "INVALID_AMOUNT", "Requested refund amount must be greater than zero."
    if req > rem:
        return (
            False,
            "REFUND_AMOUNT_EXCEEDED",
            f"Requested amount {req} exceeds remaining refundable balance {rem}.",
        )
    return True, None, f"Eligible within {policy.return_window_days}-day window (day {days_since_delivery})."


def validate_approval_rules(
    approval: MockApproval | None,
    *,
    order_id: str,
    refund_request_id: str,
    expected_amount: Decimal,
    currency: str,
    reference_date: date,
) -> tuple[bool, str | None, str]:
    """Validate approval status, scope (order/request/amount/currency), and expiration."""
    if approval is None:
        return False, "MISSING_APPROVAL", "No mock approval record found."
    if approval.status == "PENDING":
        return False, "PENDING_APPROVAL", "Approval is still pending authorized action."
    if approval.status == "REJECTED":
        return False, "REJECTED_APPROVAL", "Approval was explicitly rejected."
    if approval.status == "EXPIRED":
        return False, "EXPIRED_APPROVAL", "Approval status is expired."
    if approval.status != "APPROVED":
        return False, "INVALID_APPROVAL", f"Unsupported approval status '{approval.status}'."
    if approval.expires_on is not None and reference_date > approval.expires_on:
        return (
            False,
            "EXPIRED_APPROVAL",
            f"Approval expired on {approval.expires_on.isoformat()} (ref date {reference_date.isoformat()}).",
        )
    if approval.order_id != order_id:
        return (
            False,
            "APPROVAL_SCOPE_MISMATCH",
            f"Approval order_id '{approval.order_id}' does not match '{order_id}'.",
        )
    if approval.refund_request_id != refund_request_id:
        return (
            False,
            "APPROVAL_SCOPE_MISMATCH",
            f"Approval refund_request_id '{approval.refund_request_id}' does not match '{refund_request_id}'.",
        )
    if money(approval.approved_amount) != money(expected_amount):
        return (
            False,
            "APPROVAL_SCOPE_MISMATCH",
            f"Approved amount {money(approval.approved_amount)} does not match refund amount {money(expected_amount)}.",
        )
    if approval.currency.upper() != currency.upper():
        return (
            False,
            "APPROVAL_SCOPE_MISMATCH",
            f"Approval currency '{approval.currency}' does not match '{currency}'.",
        )
    return True, None, f"Approval '{approval.approval_id}' validated for {order_id} ({money(expected_amount)} {currency})."
