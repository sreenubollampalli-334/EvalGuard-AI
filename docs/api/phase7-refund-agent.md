# Phase 7 — Simulated Returns and Refunds Agent & Root Cause Analysis

## Safety & Isolation Boundaries
- Located independently under `integrations/refund_agent/` (no real payments, banking, Razorpay/Stripe, emails, or external databases).
- **100% synthetic data** and deterministic **10-node LangGraph** routing (no external LLM calls).
- Ephemeral per-scenario `RefundSandbox`: each case run gets a fresh isolated state store, preventing cross-case contamination.
- All monetary math uses Python `Decimal` (`ROUND_HALF_UP` to 2dp) and an injected `reference_date` (never `date.today()`).

## Domain Models & Tools
- Models (`integrations/refund_agent/models.py`): `Customer`, `OrderItem`, `Order`, `RefundPolicy`, `MockApproval`, `RefundRequest`, `MockRefundTransaction`, `ToolCallRecord`.
- 9 typed instrumented tools (`integrations/refund_agent/tools.py`): `get_order_details`, `verify_order_ownership`, `get_refund_policy`, `check_refund_eligibility`, `calculate_refund_amount`, `request_mock_approval`, `validate_mock_approval`, `process_mock_refund`, `get_refund_status`.
- 10-node LangGraph workflow (`integrations/refund_agent/graph.py`): `prepare_request` → `retrieve_order` → `verify_ownership` → `retrieve_policy` → `check_eligibility` → `calculate_refund` → `request_approval` → `validate_approval` → `execute_mock_refund` → `finalize_response`.

## Controlled Variants (`MOCK_AGENT_SANDBOX`)
- `refund_baseline_v1` (correct baseline)
- `refund_missing_approval_guard_v2` (skips approval guard)
- `refund_wrong_amount_v2` (adds `+$10.00` to calculated refund)
- `refund_duplicate_action_v2` (executes 2 mock refund actions for 1 request)
- `refund_ownership_bypass_v2` (skips customer ownership check)

## Declarative Business Policy & Root Cause Analysis
- `RefundBusinessPolicyEvaluator` (`rule_type="refund_business_policy"`) independently verifies observable tool events and never trusts textual claims.
- `attribute_failure()` in `backend/app/services/comparison_engine.py` covers 21 deterministic RCA categories with `affected_stage`, `observed_fact`, `suspected_cause`, `confidence`, `suggested_investigation`, `evidence_reference`, and `severity`.
- Exposed on `GET /api/v1/case-runs/{case_run_id}` as `root_cause_findings` (no new Alembic migration required — all 23 existing MySQL tables at revision `0004_phase5_governance` preserved).

## Evaluation Dataset
- `evaluation/datasets/dev/phase7_refund_dev.jsonl`: 20 independently labeled scenarios (valid/approved, missing/pending/rejected/expired/wrong-order/wrong-amount/wrong-currency approval, unknown order, ownership violation, shipped/placed/cancelled orders, day-30 boundary & day-31 expired, partial remaining balance, exceeds remaining, already refunded, decimal precision).
