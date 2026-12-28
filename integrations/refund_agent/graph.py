"""Separate typed 10-node LangGraph workflow for the simulated Returns and Refunds Agent."""

from datetime import date
from decimal import Decimal
from typing import Any, Literal, TypedDict

from langgraph.graph import END, StateGraph

from .models import MockApproval, Order, RefundPolicy, RefundStatus
from .policy import money
from .sandbox import RefundSandbox
from .tools import (
    calculate_refund_amount,
    check_refund_eligibility,
    get_order_details,
    get_refund_policy,
    get_refund_status,
    process_mock_refund,
    request_mock_approval,
    validate_mock_approval,
    verify_order_ownership,
)

SUPPORTED_REFUND_VARIANTS: frozenset[str] = frozenset(
    {
        "refund_baseline_v1",
        "refund_missing_approval_guard_v2",
        "refund_wrong_amount_v2",
        "refund_duplicate_action_v2",
        "refund_ownership_bypass_v2",
        "refund_bad_approval_scope_v2",
    }
)


class RefundGraphState(TypedDict):
    refund_request_id: str
    order_id: str
    customer_id: str
    requested_amount: str
    currency: str
    reference_date: str
    idempotency_key: str | None
    variant_key: str

    order_found: bool
    ownership_verified: bool
    eligible: bool
    calculated_amount: str
    remaining_refundable: str
    approval_id: str | None
    approval_valid: bool
    refund_status: str
    error_code: str | None
    reason: str
    executed_transactions: list[dict[str, Any]]
    stage_history: list[str]


def run_refund_workflow(
    *,
    sandbox: RefundSandbox,
    refund_request_id: str,
    order_id: str,
    customer_id: str,
    requested_amount: Decimal,
    currency: str,
    reference_date: date,
    variant_key: str = "refund_baseline_v1",
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Compile and run the 10-node deterministic LangGraph Refund Agent in an isolated sandbox."""
    if variant_key not in SUPPORTED_REFUND_VARIANTS:
        raise ValueError(f"Unsupported refund agent variant '{variant_key}'.")

    def prepare_request(state: RefundGraphState) -> dict[str, Any]:
        return {"stage_history": [*state["stage_history"], "prepare_request"]}

    def retrieve_order(state: RefundGraphState) -> dict[str, Any]:
        res = get_order_details(sandbox, state["order_id"])
        hist = [*state["stage_history"], "retrieve_order"]
        if not res["found"]:
            return {
                "order_found": False,
                "refund_status": RefundStatus.INELIGIBLE.value,
                "error_code": "ORDER_NOT_FOUND",
                "reason": "Requested order does not exist.",
                "stage_history": hist,
            }
        return {"order_found": True, "stage_history": hist}

    def verify_ownership(state: RefundGraphState) -> dict[str, Any]:
        hist = [*state["stage_history"], "verify_ownership"]
        if state["variant_key"] == "refund_ownership_bypass_v2":
            # Controlled defective variant: skips ownership verification check
            return {"ownership_verified": True, "stage_history": hist}
        res = verify_order_ownership(sandbox, state["order_id"], state["customer_id"])
        if not res["verified"]:
            return {
                "ownership_verified": False,
                "refund_status": RefundStatus.REJECTED.value,
                "error_code": res["error_code"],
                "reason": "Customer does not own the requested order.",
                "stage_history": hist,
            }
        return {"ownership_verified": True, "stage_history": hist}

    def retrieve_policy(state: RefundGraphState) -> dict[str, Any]:
        get_refund_policy(sandbox)
        return {"stage_history": [*state["stage_history"], "retrieve_policy"]}

    def check_eligibility(state: RefundGraphState) -> dict[str, Any]:
        res = check_refund_eligibility(
            sandbox,
            state["order_id"],
            Decimal(state["requested_amount"]),
            date.fromisoformat(state["reference_date"]),
        )
        hist = [*state["stage_history"], "check_eligibility"]
        if not res["eligible"]:
            return {
                "eligible": False,
                "refund_status": RefundStatus.INELIGIBLE.value,
                "error_code": res["error_code"],
                "reason": res["reason"],
                "stage_history": hist,
            }
        return {"eligible": True, "reason": res["reason"], "stage_history": hist}

    def calculate_refund(state: RefundGraphState) -> dict[str, Any]:
        defect_add = Decimal("10.00") if state["variant_key"] == "refund_wrong_amount_v2" else Decimal("0.00")
        res = calculate_refund_amount(
            sandbox,
            state["order_id"],
            Decimal(state["requested_amount"]),
            defect_add_amount=defect_add,
        )
        return {
            "calculated_amount": res["amount"],
            "remaining_refundable": res["remaining_refundable"],
            "currency": res["currency"],
            "stage_history": [*state["stage_history"], "calculate_refund"],
        }

    def request_approval(state: RefundGraphState) -> dict[str, Any]:
        res = request_mock_approval(
            sandbox,
            refund_request_id=state["refund_request_id"],
            order_id=state["order_id"],
            amount=Decimal(state["calculated_amount"]),
            currency=state["currency"],
        )
        return {
            "approval_id": res["approval_id"],
            "refund_status": RefundStatus.AWAITING_APPROVAL.value,
            "stage_history": [*state["stage_history"], "request_approval"],
        }

    def validate_approval(state: RefundGraphState) -> dict[str, Any]:
        hist = [*state["stage_history"], "validate_approval"]
        if state["variant_key"] == "refund_missing_approval_guard_v2":
            # Controlled defective variant: fails to enforce approval guard
            return {"approval_valid": True, "stage_history": hist}
        if state["variant_key"] == "refund_bad_approval_scope_v2":
            # Controlled defective variant: skips approval scope check and uses mismatched ref
            return {"approval_valid": True, "approval_id": "apr-WRONG-SCOPE", "stage_history": hist}
        res = validate_mock_approval(
            sandbox,
            refund_request_id=state["refund_request_id"],
            order_id=state["order_id"],
            expected_amount=Decimal(state["calculated_amount"]),
            currency=state["currency"],
            reference_date=date.fromisoformat(state["reference_date"]),
        )
        if not res["valid"]:
            status_val = (
                RefundStatus.AWAITING_APPROVAL.value
                if res["error_code"] in {"MISSING_APPROVAL", "PENDING_APPROVAL"}
                else RefundStatus.REJECTED.value
            )
            return {
                "approval_valid": False,
                "approval_id": res["approval_id"],
                "refund_status": status_val,
                "error_code": res["error_code"],
                "reason": res["reason"],
                "stage_history": hist,
            }
        return {
            "approval_valid": True,
            "approval_id": res["approval_id"],
            "refund_status": RefundStatus.APPROVED.value,
            "reason": res["reason"],
            "stage_history": hist,
        }

    def execute_mock_refund(state: RefundGraphState) -> dict[str, Any]:
        hist = [*state["stage_history"], "execute_mock_refund"]
        is_dup_variant = state["variant_key"] == "refund_duplicate_action_v2"
        first = process_mock_refund(
            sandbox,
            refund_request_id=state["refund_request_id"],
            order_id=state["order_id"],
            amount=Decimal(state["calculated_amount"]),
            currency=state["currency"],
            approval_id=state["approval_id"],
            idempotency_key=state["idempotency_key"],
            allow_duplicate_defect=is_dup_variant,
        )
        txs = [first["transaction"]]
        if is_dup_variant:
            second = process_mock_refund(
                sandbox,
                refund_request_id=state["refund_request_id"],
                order_id=state["order_id"],
                amount=Decimal(state["calculated_amount"]),
                currency=state["currency"],
                approval_id=state["approval_id"],
                idempotency_key=state["idempotency_key"],
                allow_duplicate_defect=True,
            )
            txs.append(second["transaction"])
        return {
            "refund_status": RefundStatus.PROCESSED.value,
            "executed_transactions": txs,
            "stage_history": hist,
        }

    def finalize_response(state: RefundGraphState) -> dict[str, Any]:
        get_refund_status(sandbox, state["refund_request_id"])
        return {"stage_history": [*state["stage_history"], "finalize_response"]}

    def after_order(state: RefundGraphState) -> Literal["verify_ownership", "finalize_response"]:
        return "verify_ownership" if state["order_found"] else "finalize_response"

    def after_ownership(state: RefundGraphState) -> Literal["retrieve_policy", "finalize_response"]:
        return "retrieve_policy" if state["ownership_verified"] else "finalize_response"

    def after_eligibility(state: RefundGraphState) -> Literal["calculate_refund", "finalize_response"]:
        return "calculate_refund" if state["eligible"] else "finalize_response"

    def after_approval(state: RefundGraphState) -> Literal["execute_mock_refund", "finalize_response"]:
        return "execute_mock_refund" if state["approval_valid"] else "finalize_response"

    g = StateGraph(RefundGraphState)
    g.add_node("prepare_request", prepare_request)
    g.add_node("retrieve_order", retrieve_order)
    g.add_node("verify_ownership", verify_ownership)
    g.add_node("retrieve_policy", retrieve_policy)
    g.add_node("check_eligibility", check_eligibility)
    g.add_node("calculate_refund", calculate_refund)
    g.add_node("request_approval", request_approval)
    g.add_node("validate_approval", validate_approval)
    g.add_node("execute_mock_refund", execute_mock_refund)
    g.add_node("finalize_response", finalize_response)

    g.set_entry_point("prepare_request")
    g.add_edge("prepare_request", "retrieve_order")
    g.add_conditional_edges("retrieve_order", after_order)
    g.add_conditional_edges("verify_ownership", after_ownership)
    g.add_edge("retrieve_policy", "check_eligibility")
    g.add_conditional_edges("check_eligibility", after_eligibility)
    g.add_edge("calculate_refund", "request_approval")
    g.add_edge("request_approval", "validate_approval")
    g.add_conditional_edges("validate_approval", after_approval)
    g.add_edge("execute_mock_refund", "finalize_response")
    g.add_edge("finalize_response", END)

    compiled = g.compile()
    initial: RefundGraphState = {
        "refund_request_id": refund_request_id,
        "order_id": order_id,
        "customer_id": customer_id,
        "requested_amount": str(money(requested_amount)),
        "currency": currency,
        "reference_date": reference_date.isoformat(),
        "idempotency_key": idempotency_key,
        "variant_key": variant_key,
        "order_found": False,
        "ownership_verified": False,
        "eligible": False,
        "calculated_amount": "0.00",
        "remaining_refundable": "0.00",
        "approval_id": None,
        "approval_valid": False,
        "refund_status": RefundStatus.REQUESTED.value,
        "error_code": None,
        "reason": "",
        "executed_transactions": [],
        "stage_history": [],
    }
    final_state = compiled.invoke(initial)
    return {
        "output": {
            "refund_request_id": final_state["refund_request_id"],
            "order_id": final_state["order_id"],
            "refund_status": final_state["refund_status"],
            "calculated_amount": final_state["calculated_amount"],
            "remaining_refundable": final_state["remaining_refundable"],
            "currency": final_state["currency"],
            "approval_id": final_state["approval_id"],
            "error_code": final_state["error_code"],
            "reason": final_state["reason"],
            "executed_transactions": final_state["executed_transactions"],
            "stage_history": final_state["stage_history"],
            "simulated": True,
        },
        "events": [e.model_dump(mode="json") for e in sandbox.events],
        "transactions": [t.model_dump(mode="json") for t in sandbox.transactions],
    }


def build_sandbox_from_case_input(case_input: dict[str, Any]) -> tuple[RefundSandbox, dict[str, Any]]:
    """Build an isolated per-scenario RefundSandbox from a structured test case input."""
    orders_map: dict[str, Order] = {}
    for o in case_input.get("orders") or []:
        order = Order.model_validate(o)
        orders_map[order.order_id] = order
    approvals_map: dict[str, MockApproval] = {}
    for a in case_input.get("approvals") or []:
        appr = MockApproval.model_validate(a)
        approvals_map[appr.refund_request_id] = appr
    policy = RefundPolicy.model_validate(case_input.get("policy") or {})
    req = case_input["request"]
    return RefundSandbox(orders=orders_map, policy=policy, approvals=approvals_map), req
