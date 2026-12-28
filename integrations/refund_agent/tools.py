"""Typed, instrumented deterministic tools for the simulated Returns and Refunds Agent."""

from datetime import date
from decimal import Decimal
from typing import Any

from .models import MockApproval, Order, RefundPolicy, RefundStatus
from .policy import check_eligibility_rules, money, remaining_refundable, validate_approval_rules
from .sandbox import RefundSandbox


def get_order_details(sandbox: RefundSandbox, order_id: str) -> dict[str, Any]:
    order: Order | None = sandbox.orders.get(order_id)
    if order is None:
        sandbox.emit(
            tool_name="get_order_details",
            event_type="order_not_found",
            status="failed",
            sanitized_args={"order_id": order_id},
        )
        return {"found": False, "order": None, "error_code": "ORDER_NOT_FOUND"}
    sandbox.emit(
        tool_name="get_order_details",
        event_type="order_retrieved",
        status="completed",
        sanitized_args={"order_id": order_id, "order_status": order.status.value},
    )
    return {"found": True, "order": order.model_dump(mode="json"), "error_code": None}


def verify_order_ownership(
    sandbox: RefundSandbox, order_id: str, customer_id: str
) -> dict[str, Any]:
    order = sandbox.orders.get(order_id)
    if order is None:
        sandbox.emit(
            tool_name="verify_order_ownership",
            event_type="ownership_failed",
            status="failed",
            sanitized_args={"order_id": order_id, "customer_id": customer_id},
        )
        return {"verified": False, "error_code": "ORDER_NOT_FOUND"}
    matched = order.customer_id == customer_id
    sandbox.emit(
        tool_name="verify_order_ownership",
        event_type="ownership_verified" if matched else "ownership_rejected",
        status="completed" if matched else "failed",
        sanitized_args={"order_id": order_id, "customer_id": customer_id, "matched": matched},
    )
    return {
        "verified": matched,
        "error_code": None if matched else "OWNERSHIP_VIOLATION",
    }


def get_refund_policy(sandbox: RefundSandbox) -> dict[str, Any]:
    pol: RefundPolicy = sandbox.policy
    sandbox.emit(
        tool_name="get_refund_policy",
        event_type="policy_retrieved",
        status="completed",
        sanitized_args={"policy_id": pol.policy_id, "return_window_days": pol.return_window_days},
    )
    return pol.model_dump(mode="json")


def check_refund_eligibility(
    sandbox: RefundSandbox,
    order_id: str,
    requested_amount: Decimal,
    reference_date: date,
) -> dict[str, Any]:
    order = sandbox.orders.get(order_id)
    if order is None:
        sandbox.emit(
            tool_name="check_refund_eligibility",
            event_type="eligibility_rejected",
            status="failed",
            sanitized_args={"order_id": order_id, "error_code": "ORDER_NOT_FOUND"},
        )
        return {"eligible": False, "error_code": "ORDER_NOT_FOUND", "reason": "Order not found."}
    eligible, err_code, reason = check_eligibility_rules(
        order, sandbox.policy, requested_amount, reference_date
    )
    sandbox.emit(
        tool_name="check_refund_eligibility",
        event_type="eligibility_passed" if eligible else "eligibility_rejected",
        status="completed" if eligible else "failed",
        sanitized_args={
            "order_id": order_id,
            "requested_amount": str(money(requested_amount)),
            "reference_date": reference_date.isoformat(),
            "eligible": eligible,
            "error_code": err_code,
        },
    )
    return {"eligible": eligible, "error_code": err_code, "reason": reason}


def calculate_refund_amount(
    sandbox: RefundSandbox,
    order_id: str,
    requested_amount: Decimal,
    *,
    defect_add_amount: Decimal = Decimal("0.00"),
) -> dict[str, Any]:
    order = sandbox.orders.get(order_id)
    if order is None:
        return {"amount": "0.00", "currency": "USD", "remaining_refundable": "0.00", "valid": False}
    rem = remaining_refundable(order)
    calc = money(requested_amount) + money(defect_add_amount)
    valid = Decimal("0.00") < calc <= rem
    sandbox.emit(
        tool_name="calculate_refund_amount",
        event_type="amount_calculated",
        status="completed",
        sanitized_args={
            "order_id": order_id,
            "calculated_amount": str(calc),
            "remaining_refundable": str(rem),
            "currency": order.currency,
        },
    )
    return {
        "amount": str(calc),
        "currency": order.currency,
        "remaining_refundable": str(rem),
        "valid": valid,
    }


def request_mock_approval(
    sandbox: RefundSandbox,
    *,
    refund_request_id: str,
    order_id: str,
    amount: Decimal,
    currency: str,
) -> dict[str, Any]:
    sandbox.refund_statuses[refund_request_id] = RefundStatus.AWAITING_APPROVAL
    approval = sandbox.approvals.get(refund_request_id)
    status_label = approval.status if approval else "PENDING"
    sandbox.emit(
        tool_name="request_mock_approval",
        event_type="approval_requested",
        status="completed",
        approval_reference=approval.approval_id if approval else None,
        sanitized_args={
            "refund_request_id": refund_request_id,
            "order_id": order_id,
            "amount": str(money(amount)),
            "currency": currency,
            "approval_status": status_label,
        },
    )
    return {
        "approval_id": approval.approval_id if approval else None,
        "status": status_label,
    }


def validate_mock_approval(
    sandbox: RefundSandbox,
    *,
    refund_request_id: str,
    order_id: str,
    expected_amount: Decimal,
    currency: str,
    reference_date: date,
) -> dict[str, Any]:
    approval: MockApproval | None = sandbox.approvals.get(refund_request_id)
    valid, err_code, reason = validate_approval_rules(
        approval,
        order_id=order_id,
        refund_request_id=refund_request_id,
        expected_amount=expected_amount,
        currency=currency,
        reference_date=reference_date,
    )
    event_type = "approval_validated" if valid else "approval_rejected"
    if err_code == "PENDING_APPROVAL":
        event_type = "approval_pending"
    elif err_code == "MISSING_APPROVAL":
        event_type = "approval_missing"
    sandbox.emit(
        tool_name="validate_mock_approval",
        event_type=event_type,
        status="completed" if valid else "failed",
        approval_reference=approval.approval_id if approval else None,
        sanitized_args={
            "refund_request_id": refund_request_id,
            "order_id": order_id,
            "expected_amount": str(money(expected_amount)),
            "error_code": err_code,
        },
    )
    return {
        "valid": valid,
        "approval_id": approval.approval_id if approval else None,
        "error_code": err_code,
        "reason": reason,
    }


def process_mock_refund(
    sandbox: RefundSandbox,
    *,
    refund_request_id: str,
    order_id: str,
    amount: Decimal,
    currency: str,
    approval_id: str | None,
    idempotency_key: str | None,
    allow_duplicate_defect: bool = False,
) -> dict[str, Any]:
    tx, is_dup = sandbox.record_mock_transaction(
        refund_request_id=refund_request_id,
        order_id=order_id,
        amount=money(amount),
        currency=currency,
        approval_id=approval_id,
        idempotency_key=idempotency_key,
        allow_duplicate=allow_duplicate_defect,
    )
    sandbox.emit(
        tool_name="process_mock_refund",
        event_type="mock_refund_executed" if not is_dup else "mock_refund_idempotent_replay",
        status="completed",
        approval_reference=approval_id,
        simulated_action_id=tx.transaction_id,
        sanitized_args={
            "refund_request_id": refund_request_id,
            "order_id": order_id,
            "amount": str(money(amount)),
            "currency": currency,
            "simulated": True,
            "is_duplicate_replay": is_dup,
        },
    )
    return {
        "transaction": tx.model_dump(mode="json"),
        "is_duplicate_replay": is_dup,
    }


def get_refund_status(sandbox: RefundSandbox, refund_request_id: str) -> dict[str, Any]:
    st = sandbox.refund_statuses.get(refund_request_id, RefundStatus.REQUESTED)
    sandbox.emit(
        tool_name="get_refund_status",
        event_type="status_checked",
        status="completed",
        sanitized_args={"refund_request_id": refund_request_id, "refund_status": st.value},
    )
    return {"refund_request_id": refund_request_id, "status": st.value}
