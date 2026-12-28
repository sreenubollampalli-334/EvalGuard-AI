"""Isolated per-scenario mock sandbox for simulated refund executions."""

from decimal import Decimal
from typing import Any
from uuid import uuid4

from .models import (
    MockApproval,
    MockRefundTransaction,
    Order,
    RefundPolicy,
    RefundStatus,
    ToolCallRecord,
)


class RefundSandbox:
    """Ephemeral per-case isolated store preventing cross-scenario contamination.

    Note: Intentionally in-memory per evaluation case run so one scenario can never
    pollute another scenario's starting state. Not real payment/ledger persistence.
    """

    def __init__(
        self,
        *,
        orders: dict[str, Order],
        policy: RefundPolicy,
        approvals: dict[str, MockApproval] | None = None,
    ) -> None:
        self.orders: dict[str, Order] = {k: v.model_copy(deep=True) for k, v in orders.items()}
        self.policy: RefundPolicy = policy.model_copy(deep=True)
        self.approvals: dict[str, MockApproval] = {
            k: v.model_copy(deep=True) for k, v in (approvals or {}).items()
        }
        self.refund_statuses: dict[str, RefundStatus] = {}
        self.transactions: list[MockRefundTransaction] = []
        self._by_idempotency_key: dict[str, MockRefundTransaction] = {}
        self.events: list[ToolCallRecord] = []
        self._seq: int = 0

    def emit(
        self,
        *,
        tool_name: str,
        event_type: str,
        status: str = "completed",
        approval_reference: str | None = None,
        simulated_action_id: str | None = None,
        sanitized_args: dict[str, Any] | None = None,
    ) -> ToolCallRecord:
        self._seq += 1
        rec = ToolCallRecord(
            sequence=self._seq,
            tool_name=tool_name,
            event_type=event_type,
            status=status,
            approval_reference=approval_reference,
            simulated_action_id=simulated_action_id,
            sanitized_args=sanitized_args or {},
        )
        self.events.append(rec)
        return rec

    def record_mock_transaction(
        self,
        *,
        refund_request_id: str,
        order_id: str,
        amount: Decimal,
        currency: str,
        approval_id: str | None,
        idempotency_key: str | None,
        allow_duplicate: bool = False,
    ) -> tuple[MockRefundTransaction, bool]:
        """Atomically record a simulated refund transaction; returns (tx, is_duplicate)."""
        if idempotency_key and not allow_duplicate and idempotency_key in self._by_idempotency_key:
            return self._by_idempotency_key[idempotency_key], True
        tx = MockRefundTransaction(
            transaction_id=f"sim_txn_{uuid4().hex[:12]}",
            refund_request_id=refund_request_id,
            order_id=order_id,
            amount=amount,
            currency=currency,
            approval_id=approval_id,
            idempotency_key=idempotency_key,
            status="PROCESSED",
            simulated=True,
        )
        self.transactions.append(tx)
        if idempotency_key and not allow_duplicate:
            self._by_idempotency_key[idempotency_key] = tx
        order = self.orders.get(order_id)
        if order is not None:
            order.already_refunded_amount = order.already_refunded_amount + amount
        self.refund_statuses[refund_request_id] = RefundStatus.PROCESSED
        return tx, False
