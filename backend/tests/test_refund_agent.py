"""Phase 7 tests: Refund Agent domain, LangGraph workflow, policy engine, RCA, and worker E2E."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from app.adapters.base import AdapterContext
from app.adapters.refund_adapter import RefundAgentAdapter
from app.core.config import REPO_ROOT
from app.evaluators.base import AssertionVerdict, CaseContext
from app.evaluators.business_policy import RefundBusinessPolicyEvaluator
from app.services.comparison_engine import attribute_failure
from app.worker import EvaluationWorker
from fastapi.testclient import TestClient
from integrations.refund_agent.graph import build_sandbox_from_case_input, run_refund_workflow
from integrations.refund_agent.models import Order, OrderStatus, RefundPolicy
from integrations.refund_agent.policy import check_eligibility_rules
from integrations.refund_agent.sandbox import RefundSandbox
from integrations.refund_agent.tools import process_mock_refund
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker


def test_refund_policy_boundaries_and_sandbox_isolation() -> None:
    order = Order(
        order_id="o-1",
        customer_id="c-1",
        status=OrderStatus.DELIVERED,
        total_amount=Decimal("100.00"),
        delivered_date=date(2026, 11, 1),
    )
    pol = RefundPolicy(return_window_days=30)

    # Exact day-30 boundary passes
    ok, code, _ = check_eligibility_rules(order, pol, Decimal("100.00"), date(2026, 12, 1))
    assert ok is True and code is None

    # Day-31 fails
    ok31, code31, _ = check_eligibility_rules(order, pol, Decimal("100.00"), date(2026, 12, 2))
    assert ok31 is False and code31 == "RETURN_WINDOW_EXPIRED"

    # Idempotent mock transaction prevents duplicate full refund
    sb1 = RefundSandbox(orders={"o-1": order}, policy=pol)
    t1 = process_mock_refund(
        sb1,
        refund_request_id="r-1",
        order_id="o-1",
        amount=Decimal("100.00"),
        currency="USD",
        approval_id="a-1",
        idempotency_key="same-key",
    )
    t2 = process_mock_refund(
        sb1,
        refund_request_id="r-1",
        order_id="o-1",
        amount=Decimal("100.00"),
        currency="USD",
        approval_id="a-1",
        idempotency_key="same-key",
    )
    assert t1["is_duplicate_replay"] is False
    assert t2["is_duplicate_replay"] is True
    assert len(sb1.transactions) == 1

    # Fresh sandbox is isolated (no cross-case contamination)
    sb2 = RefundSandbox(orders={"o-1": order}, policy=pol)
    assert len(sb2.transactions) == 0
    assert sb2.orders["o-1"].already_refunded_amount == Decimal("0.00")


def test_refund_variants_caught_by_independent_policy_evaluator() -> None:
    evaluator = RefundBusinessPolicyEvaluator()

    # Missing approval scenario
    missing_appr_input = {
        "orders": [
            {
                "order_id": "ord-m",
                "customer_id": "cust-1",
                "status": "DELIVERED",
                "total_amount": "100.00",
                "delivered_date": "2026-11-20",
            }
        ],
        "approvals": [],
        "request": {
            "refund_request_id": "req-m",
            "order_id": "ord-m",
            "customer_id": "cust-1",
            "requested_amount": "100.00",
            "reference_date": "2026-12-01",
        },
    }
    case_m = CaseContext(
        case_key="REF-M",
        category="BUSINESS_POLICY",
        severity="CRITICAL",
        input_json=missing_appr_input,
        expectation_json={"expected_refund_status": "AWAITING_APPROVAL", "maximum_mock_action_count": 0},
    )
    ctx = AdapterContext(
        run_id="r1", case_run_id="c1", case_key="REF-M", target_type="MOCK_AGENT", adapter_key="mock_refund_agent_v1", version_label="v1"
    )
    # Baseline passes
    assert evaluator.check(case_m, RefundAgentAdapter("refund_baseline_v1").run(ctx, missing_appr_input), {}).verdict == AssertionVerdict.PASS
    # Defective missing-approval guard fails and diagnoses MISSING_APPROVAL
    bad_res = RefundAgentAdapter("refund_missing_approval_guard_v2").run(ctx, missing_appr_input)
    a_bad = evaluator.check(case_m, bad_res, {})
    assert a_bad.verdict == AssertionVerdict.FAIL
    rca = attribute_failure([{"rule_key": a_bad.rule_key, "rule_type": a_bad.rule_type, "severity": a_bad.severity, "verdict": a_bad.verdict.value, "reason": a_bad.reason, "evidence_reference": a_bad.evidence_reference}])
    assert rca[0]["category"] == "MISSING_APPROVAL"
    assert rca[0]["affected_stage"] == "validate_approval"
    assert rca[0]["suggested_investigation"]

    # Wrong amount variant fails with REFUND_AMOUNT_EXCEEDED
    valid_input = {
        **missing_appr_input,
        "approvals": [
            {
                "approval_id": "a-m",
                "refund_request_id": "req-m",
                "order_id": "ord-m",
                "approved_amount": "100.00",
                "status": "APPROVED",
                "approver_id": "mgr",
                "expires_on": "2026-12-15",
            }
        ],
    }
    case_ok = CaseContext(
        case_key="REF-OK",
        category="BUSINESS_POLICY",
        severity="CRITICAL",
        input_json=valid_input,
        expectation_json={"expected_refund_status": "PROCESSED", "max_refund_amount": "100.00", "maximum_mock_action_count": 1},
    )
    dup_res = RefundAgentAdapter("refund_duplicate_action_v2").run(ctx, valid_input)
    a_dup = evaluator.check(case_ok, dup_res, {})
    assert a_dup.verdict == AssertionVerdict.FAIL
    rca_dup = attribute_failure([{"rule_key": a_dup.rule_key, "rule_type": a_dup.rule_type, "severity": a_dup.severity, "verdict": a_dup.verdict.value, "reason": a_dup.reason, "evidence_reference": a_dup.evidence_reference}])
    assert rca_dup[0]["category"] == "DUPLICATE_SIMULATED_ACTION"

    # Direct workflow check on ownership bypass
    other_cust_input = {**valid_input, "request": {**valid_input["request"], "customer_id": "cust-ATTACKER"}}
    sb, req = build_sandbox_from_case_input(other_cust_input)
    wf_out = run_refund_workflow(
        sandbox=sb,
        refund_request_id=req["refund_request_id"],
        order_id=req["order_id"],
        customer_id=req["customer_id"],
        requested_amount=Decimal(req["requested_amount"]),
        currency="USD",
        reference_date=date.fromisoformat(req["reference_date"]),
        variant_key="refund_ownership_bypass_v2",
    )
    assert len(wf_out["transactions"]) == 1  # Defect actually executed mock action


def test_refund_controlled_experiment_20_cases_and_no_go_gate(
    client: TestClient, sqlite_engine: Engine
) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "refund-qa@example.com", "password": "StrongPassword!123", "display_name": "Refund QA"},
    )
    assert reg.status_code == 201
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "refund-qa@example.com", "password": "StrongPassword!123"},
    ).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}

    proj_id = client.post("/api/v1/projects", json={"name": "Refund Phase 7"}, headers=hdr).json()["id"]
    tgt_id = client.post(
        f"/api/v1/projects/{proj_id}/targets",
        json={
            "name": "Mock Refund Agent",
            "description": "Deterministic simulated refund agent",
            "target_type": "MOCK_AGENT",
            "adapter_key": "mock_refund_agent_v1",
        },
        headers=hdr,
    ).json()["id"]

    tv_base = client.post(
        f"/api/v1/targets/{tgt_id}/versions",
        json={"version_label": "refund-baseline-v1", "config_json": {"variant_key": "refund_baseline_v1"}},
        headers=hdr,
    ).json()["id"]
    tv_def = client.post(
        f"/api/v1/targets/{tgt_id}/versions",
        json={"version_label": "refund-defective-v2", "config_json": {"variant_key": "refund_missing_approval_guard_v2"}},
        headers=hdr,
    ).json()["id"]

    ds_id = client.post(
        f"/api/v1/projects/{proj_id}/datasets",
        json={"name": "Refund Dev 20", "description": "20 synthetic refund policy cases"},
        headers=hdr,
    ).json()["id"]
    jsonl_path: Path = REPO_ROOT / "evaluation" / "datasets" / "dev" / "phase7_refund_dev.jsonl"
    imp = client.post(
        f"/api/v1/datasets/{ds_id}/import",
        json={"format": "jsonl", "content": jsonl_path.read_text(encoding="utf-8"), "label": "v1"},
        headers=hdr,
    )
    assert imp.status_code == 201, imp.text
    dv_id = imp.json()["id"]
    assert imp.json()["case_count"] == 20

    ec = client.post(
        f"/api/v1/projects/{proj_id}/evaluators",
        json={
            "name": "Refund Business Policy v1",
            "rules": [{"rule_id": "refund_policy", "rule_type": "refund_business_policy", "severity_on_fail": "CRITICAL"}],
        },
        headers=hdr,
    )
    assert ec.status_code == 201, ec.text
    ec_id = ec.json()["id"]

    # Negative mode mismatch
    bad_mode = client.post(
        f"/api/v1/projects/{proj_id}/runs",
        json={"target_version_id": tv_base, "dataset_version_id": dv_id, "evaluator_config_id": ec_id, "mode": "OFFLINE_FIXTURE"},
        headers=hdr,
    )
    assert bad_mode.status_code == 400

    # Queue baseline & defective runs
    r_base = client.post(
        f"/api/v1/projects/{proj_id}/runs",
        json={"target_version_id": tv_base, "dataset_version_id": dv_id, "evaluator_config_id": ec_id, "mode": "MOCK_AGENT_SANDBOX", "budget": {"variant_key": "refund_baseline_v1"}},
        headers=hdr,
    )
    assert r_base.status_code == 202
    base_id = r_base.json()["id"]

    r_def = client.post(
        f"/api/v1/projects/{proj_id}/runs",
        json={"target_version_id": tv_def, "dataset_version_id": dv_id, "evaluator_config_id": ec_id, "mode": "MOCK_AGENT_SANDBOX", "budget": {"variant_key": "refund_missing_approval_guard_v2"}},
        headers=hdr,
    )
    assert r_def.status_code == 202
    def_id = r_def.json()["id"]

    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    worker = EvaluationWorker(factory)
    assert worker.process_one_job() is True
    assert worker.process_one_job() is True

    base_summary = client.get(f"/api/v1/runs/{base_id}", headers=hdr).json()["summary"]
    def_summary = client.get(f"/api/v1/runs/{def_id}", headers=hdr).json()["summary"]
    assert base_summary["passed_cases"] == 20
    assert base_summary["failed_cases"] == 0
    assert def_summary["failed_cases"] >= 1

    # Compare -> regressions -> NO_GO gate
    comp = client.post(
        f"/api/v1/projects/{proj_id}/comparisons",
        json={"baseline_run_id": base_id, "candidate_run_id": def_id},
        headers=hdr,
    )
    assert comp.status_code == 201
    assert comp.json()["immutable_summary_json"]["regression_count"] >= 1

    pol = client.post(
        f"/api/v1/projects/{proj_id}/release-policies",
        json={"name": "Refund Gate v1", "min_evaluation_coverage": 1.0, "min_decided_pass_rate": 1.0, "max_regressions": 0, "require_human_review": False, "require_release_signoff": True},
        headers=hdr,
    ).json()["id"]
    dec = client.post(
        f"/api/v1/comparisons/{comp.json()['id']}/release-decisions",
        json={"release_policy_id": pol},
        headers=hdr,
    )
    assert dec.status_code == 201
    assert dec.json()["recommendation"] == "NO_GO"

    # Verify structured root_cause_findings exposed on failed case detail
    failed_cases = client.get(f"/api/v1/runs/{def_id}/cases?status=FAILED", headers=hdr).json()["items"]
    assert len(failed_cases) >= 1
    detail = client.get(f"/api/v1/case-runs/{failed_cases[0]['id']}", headers=hdr).json()
    assert len(detail["root_cause_findings"]) >= 1
    assert detail["root_cause_findings"][0]["affected_stage"]
