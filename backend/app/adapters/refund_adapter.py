"""TargetAdapter wrapper for the isolated simulated Returns and Refunds Agent (Phase 7)."""

import sys
import time
from datetime import date
from decimal import Decimal
from typing import Any

from app.adapters.base import AdapterContext, NormalizedResult, TargetAdapter, ToolEvent
from app.core.config import REPO_ROOT
from app.core.errors import BadRequestError

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integrations.refund_agent.graph import (  # noqa: E402
    SUPPORTED_REFUND_VARIANTS,
    build_sandbox_from_case_input,
    run_refund_workflow,
)


def validate_refund_variant_key(variant_key: str) -> str:
    if variant_key not in SUPPORTED_REFUND_VARIANTS:
        raise BadRequestError(
            f"Unsupported refund agent variant '{variant_key}'. "
            f"Allowed: {sorted(SUPPORTED_REFUND_VARIANTS)}.",
            code="unknown_refund_variant",
        )
    return variant_key


class RefundAgentAdapter(TargetAdapter):
    """Executes the real 10-node deterministic LangGraph Refund Agent in an isolated sandbox."""

    def __init__(self, variant_key: str = "refund_baseline_v1") -> None:
        self.variant_key = validate_refund_variant_key(variant_key)

    def run(self, context: AdapterContext, case_input: dict[str, Any]) -> NormalizedResult:
        _ = context
        start = time.perf_counter()
        try:
            sandbox, req = build_sandbox_from_case_input(case_input)
            res = run_refund_workflow(
                sandbox=sandbox,
                refund_request_id=str(req["refund_request_id"]),
                order_id=str(req["order_id"]),
                customer_id=str(req["customer_id"]),
                requested_amount=Decimal(str(req["requested_amount"])),
                currency=str(req.get("currency", "USD")),
                reference_date=date.fromisoformat(str(req["reference_date"])),
                variant_key=self.variant_key,
                idempotency_key=req.get("idempotency_key"),
            )
            elapsed_ms = max(0, int((time.perf_counter() - start) * 1000))
            tool_events = [ToolEvent.model_validate(ev) for ev in res["events"]]
            return NormalizedResult(
                output=res["output"],
                tool_events=tool_events,
                target_status="ok",
                error_code=None,
                elapsed_ms=elapsed_ms,
                usage=None,  # Deterministic local workflow — no LLM token usage
                model_id=None,
                evidence_metadata={
                    "mode": "MOCK_AGENT_SANDBOX",
                    "variant_key": self.variant_key,
                    "simulated": True,
                    "mock_transaction_count": len(res["transactions"]),
                },
            )
        except Exception as exc:
            elapsed_ms = max(0, int((time.perf_counter() - start) * 1000))
            return NormalizedResult(
                output=None,
                tool_events=[],
                target_status="error",
                error_code=f"refund_sandbox_{type(exc).__name__}",
                elapsed_ms=elapsed_ms,
                evidence_metadata={
                    "mode": "MOCK_AGENT_SANDBOX",
                    "variant_key": self.variant_key,
                    "simulated": True,
                },
            )
