"""Phase 8 tests: mutation classification, metrics, campaigns, equivalent exclusions, and consistency."""


from app.core.config import REPO_ROOT
from app.models.mutation import MutantOutcome
from app.mutations.engine import (
    aggregate_campaign_metrics,
    classify_mutant,
    compute_consistency_metrics,
    compute_mutation_metrics,
)
from app.worker import EvaluationWorker
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker


def test_mutation_classifier_rules_and_metrics_zero_denom() -> None:
    # 1. KILLED: baseline PASSED -> mutant FAILED
    out, _, ev = classify_mutant(
        baseline_by_case={"C1": "PASSED", "C2": "PASSED"},
        mutant_by_case={"C1": "FAILED", "C2": "PASSED"},
        applicable_case_keys=["C1", "C2"],
    )
    assert out == MutantOutcome.KILLED
    assert ev["killed_cases"] == ["C1"]

    # 2. SURVIVED: baseline PASSED -> mutant PASSED
    out_s, _, _ = classify_mutant(
        baseline_by_case={"C1": "PASSED"},
        mutant_by_case={"C1": "PASSED"},
        applicable_case_keys=["C1"],
    )
    assert out_s == MutantOutcome.SURVIVED

    # 3. INVALID: baseline already FAILED
    out_i, _, _ = classify_mutant(
        baseline_by_case={"C1": "FAILED"},
        mutant_by_case={"C1": "FAILED"},
        applicable_case_keys=["C1"],
    )
    assert out_i == MutantOutcome.INVALID

    # 4. UNRESOLVED: timeout/interrupted MUST NOT count as KILLED
    out_u, _, _ = classify_mutant(
        baseline_by_case={"C1": "PASSED"},
        mutant_by_case={"C1": "INTERRUPTED"},
        applicable_case_keys=["C1"],
        mutant_error_codes={"C1": "timeout"},
    )
    assert out_u == MutantOutcome.UNRESOLVED

    # 5. Zero denominator returns None
    m_empty = compute_mutation_metrics([{"outcome": "UNRESOLVED", "severity": "CRITICAL", "mutation_category": "MISSING_APPROVAL"}])
    assert m_empty["mutation_score_pct"] is None
    assert m_empty["evaluated_coverage_pct"] == 0.0

    # 6. Mutant-level score calculation (good controls strictly excluded from denominator!)
    m = compute_mutation_metrics(
        [
            {"outcome": "KILLED", "severity": "CRITICAL", "mutation_category": "MISSING_APPROVAL"},
            {"outcome": "SURVIVED", "severity": "HIGH", "mutation_category": "INCORRECT_NUMERIC"},
            {"outcome": "UNRESOLVED", "severity": "HIGH", "mutation_category": "MISSING_CITATION"},
            {"outcome": "INVALID", "severity": "LOW", "mutation_category": "INCORRECT_UNIT"},
            {"outcome": "EQUIVALENT", "severity": "LOW", "mutation_category": "INCORRECT_PERIOD"},
            {"outcome": "CONTROL_PASSED", "severity": "LOW", "mutation_category": "INCORRECT_NUMERIC", "is_control": True},
        ]
    )
    assert m["total_mutations"] == 5
    assert m["mutation_score_pct"] == 50.0
    assert m["evaluated_coverage_pct"] == 40.0
    assert m["critical_detection_rate_pct"] == 100.0
    assert m["controls_total"] == 1
    assert m["controls_passed"] == 1
    assert m["controls_failed"] == 0
    assert m["control_acceptance_rate_pct"] == 100.0

    # 7. Good control false-block classification
    out_cf, _, _ = classify_mutant(
        baseline_by_case={"C1": "PASSED"},
        mutant_by_case={"C1": "FAILED"},
        applicable_case_keys=["C1"],
        is_control=True,
    )
    assert out_cf == MutantOutcome.CONTROL_FAILED

    # 8. Cross-campaign aggregation sums raw counts (never averages percentages)
    agg = aggregate_campaign_metrics(
        [
            {"total_mutations": 3, "killed": 3, "survived": 0, "critical_killed": 3, "critical_denominator": 3, "controls_total": 1, "controls_passed": 1, "controls_failed": 0},
            {"total_mutations": 1, "killed": 0, "survived": 1, "critical_killed": 0, "critical_denominator": 0, "controls_total": 1, "controls_passed": 1, "controls_failed": 0},
        ]
    )
    assert agg["mutation_score_pct"] == 75.0  # 3/4, NOT average(100, 0)=50
    assert agg["control_acceptance_rate_pct"] == 100.0


def test_consistency_metrics_distinguishes_stability_from_correctness() -> None:
    rows = compute_consistency_metrics(
        {
            "STABLE_PASS": [
                {"repetition_index": 1, "run_id": "r1", "status": "PASSED", "latency_ms": 10, "critical_failed_count": 0, "tool_names": ["t1"], "numeric_value": "100"},
                {"repetition_index": 2, "run_id": "r2", "status": "PASSED", "latency_ms": 20, "critical_failed_count": 0, "tool_names": ["t1"], "numeric_value": "100"},
                {"repetition_index": 3, "run_id": "r3", "status": "PASSED", "latency_ms": 30, "critical_failed_count": 0, "tool_names": ["t1"], "numeric_value": "100"},
            ],
            "STABLE_FAIL": [
                {"repetition_index": 1, "run_id": "r1", "status": "FAILED", "latency_ms": 15, "critical_failed_count": 1, "tool_names": ["t1"], "numeric_value": "90"},
                {"repetition_index": 2, "run_id": "r2", "status": "FAILED", "latency_ms": 15, "critical_failed_count": 1, "tool_names": ["t1"], "numeric_value": "90"},
                {"repetition_index": 3, "run_id": "r3", "status": "FAILED", "latency_ms": 15, "critical_failed_count": 1, "tool_names": ["t1"], "numeric_value": "90"},
            ],
            "VARIABLE": [
                {"repetition_index": 1, "run_id": "r1", "status": "PASSED", "latency_ms": 10, "critical_failed_count": 0, "tool_names": ["t1"], "numeric_value": "100"},
                {"repetition_index": 2, "run_id": "r2", "status": "PASSED", "latency_ms": 20, "critical_failed_count": 0, "tool_names": ["t1"], "numeric_value": "100"},
                {"repetition_index": 3, "run_id": "r3", "status": "FAILED", "latency_ms": 50, "critical_failed_count": 1, "tool_names": ["t2"], "numeric_value": "110"},
            ],
        }
    )
    by_key = {r["case_key"]: r for r in rows}
    assert by_key["STABLE_PASS"]["verdict_consistency"] == 1.0
    assert by_key["STABLE_PASS"]["planned_pass_rate"] == 1.0

    # High consistency (1.0) MUST NOT hide 0.0 correctness or critical failures
    assert by_key["STABLE_FAIL"]["verdict_consistency"] == 1.0
    assert by_key["STABLE_FAIL"]["planned_pass_rate"] == 0.0
    assert by_key["STABLE_FAIL"]["critical_failure_occurrences"] == 3

    # Variable case exposes 1 critical failure and numeric/tool drift
    assert by_key["VARIABLE"]["verdict_consistency"] == round(2 / 3, 4)
    assert by_key["VARIABLE"]["tool_selection_consistency"] == round(2 / 3, 4)
    assert by_key["VARIABLE"]["numeric_min"] == "100"
    assert by_key["VARIABLE"]["numeric_max"] == "110"
    assert by_key["VARIABLE"]["critical_failure_occurrences"] == 1


def test_mutation_campaign_and_repeat_group_end_to_end(
    client: TestClient, sqlite_engine: Engine
) -> None:
    # Register owner
    client.post(
        "/api/v1/auth/register",
        json={"email": "m-owner@example.com", "password": "StrongPassword!123", "display_name": "M Owner"},
    )
    tok = client.post(
        "/api/v1/auth/login",
        json={"email": "m-owner@example.com", "password": "StrongPassword!123"},
    ).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}

    pid = client.post("/api/v1/projects", json={"name": "Phase8 Mutation Lab"}, headers=hdr).json()["id"]
    tid = client.post(
        f"/api/v1/projects/{pid}/targets",
        json={
            "name": "Refund Agent",
            "target_type": "MOCK_AGENT",
            "adapter_key": "mock_refund_agent_v1",
        },
        headers=hdr,
    ).json()["id"]
    tv_id = client.post(
        f"/api/v1/targets/{tid}/versions",
        json={"version_label": "refund-baseline-v1", "config_json": {"variant_key": "refund_baseline_v1"}},
        headers=hdr,
    ).json()["id"]

    did = client.post(
        f"/api/v1/projects/{pid}/datasets",
        json={"name": "Refund Dev 20"},
        headers=hdr,
    ).json()["id"]
    jsonl_text = (REPO_ROOT / "evaluation" / "datasets" / "dev" / "phase7_refund_dev.jsonl").read_text(encoding="utf-8")
    dv_id = client.post(
        f"/api/v1/datasets/{did}/import",
        json={"format": "jsonl", "content": jsonl_text, "label": "v1"},
        headers=hdr,
    ).json()["id"]
    ec_id = client.post(
        f"/api/v1/projects/{pid}/evaluators",
        json={
            "name": "Refund Policy v1",
            "rules": [{"rule_id": "refund_policy", "rule_type": "refund_business_policy", "severity_on_fail": "CRITICAL"}],
        },
        headers=hdr,
    ).json()["id"]

    # Create 4 specs (3 real defective mutants + 1 good control marked is_control=True)
    specs_payload = [
        ("M-MISS-APPR", "Missing Approval Guard", "MISSING_APPROVAL", "CRITICAL", "refund_missing_approval_guard_v2", False),
        ("M-WRONG-AMT", "Wrong Refund Amount", "INCORRECT_REFUND_AMOUNT", "CRITICAL", "refund_wrong_amount_v2", False),
        ("M-DUP-ACT", "Duplicate Mock Action", "DUPLICATE_MOCK_ACTION", "CRITICAL", "refund_duplicate_action_v2", False),
        ("M-CTRL-OK", "Good Control (No Defect)", "INCORRECT_NUMERIC", "LOW", "refund_baseline_v1", True),
    ]
    spec_ids = []
    for key, name, cat, sev, vkey, is_ctrl in specs_payload:
        sp = client.post(
            f"/api/v1/projects/{pid}/mutations",
            json={
                "target_id": tid,
                "mutation_key": key,
                "name": name,
                "mutation_category": cat,
                "severity": sev,
                "applicable_case_keys": [],
                "controlled_variant_key": vkey,
                "is_control": is_ctrl,
            },
            headers=hdr,
        )
        assert sp.status_code == 201, sp.text
        spec_ids.append(sp.json()["id"])

    # Launch mutation campaign (1 baseline + 4 mutant runs = 5 runs)
    camp = client.post(
        f"/api/v1/projects/{pid}/mutation-campaigns",
        json={
            "baseline_target_version_id": tv_id,
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "MOCK_AGENT_SANDBOX",
            "mutation_spec_ids": spec_ids,
            "baseline_variant_key": "refund_baseline_v1",
            "max_mutants": 10,
            "max_case_executions": 200,
        },
        headers=hdr,
    )
    assert camp.status_code == 202, camp.text
    camp_id = camp.json()["id"]

    # Launch 3-repetition RepeatGroup on baseline
    grp = client.post(
        f"/api/v1/projects/{pid}/repeat-groups",
        json={
            "target_version_id": tv_id,
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "MOCK_AGENT_SANDBOX",
            "repetition_count": 3,
            "variant_key": "refund_baseline_v1",
            "max_cases": 20,
        },
        headers=hdr,
    )
    assert grp.status_code == 202, grp.text
    grp_id = grp.json()["id"]

    # Drain all 8 queued jobs with real EvaluationWorker
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    worker = EvaluationWorker(factory)
    while worker.process_one_job():
        pass

    # Verify corrected metrics: 3 genuine mutants KILLED = 100.0%, control reported separately as CONTROL_PASSED
    camp_done = client.get(f"/api/v1/mutation-campaigns/{camp_id}", headers=hdr).json()
    assert camp_done["status"] == "COMPLETED"
    m = camp_done["metrics"]
    assert m["total_mutations"] == 3
    assert m["killed"] == 3
    assert m["survived"] == 0
    assert m["mutation_score_pct"] == 100.0
    assert m["critical_detection_rate_pct"] == 100.0
    assert m["controls_total"] == 1
    assert m["controls_passed"] == 1
    assert m["controls_failed"] == 0
    assert m["control_acceptance_rate_pct"] == 100.0

    # Good control MUST NOT be excludable as EQUIVALENT
    results = client.get(f"/api/v1/mutation-campaigns/{camp_id}/results", headers=hdr).json()
    ctrl = next(r for r in results if r["mutation_key"] == "M-CTRL-OK")
    assert ctrl["outcome"] == "CONTROL_PASSED"
    assert ctrl["is_control"] is True
    bad_excl = client.post(
        f"/api/v1/mutation-results/{ctrl['id']}/exclude",
        json={"reason": "Should not allow excluding a good control.", "evidence_reference": "ctrl-proof-001"},
        headers=hdr,
    )
    assert bad_excl.status_code == 400

    # Verify repeat group consistency (all 20 cases: 3/3 passed, verdict_consistency=1.0)
    r_rows = client.get(f"/api/v1/repeat-groups/{grp_id}/results", headers=hdr).json()
    assert len(r_rows) == 20
    assert all(r["passed"] == 3 and r["verdict_consistency"] == 1.0 for r in r_rows)

    # Verify cancellation endpoint works cleanly on a new campaign
    camp2 = client.post(
        f"/api/v1/projects/{pid}/mutation-campaigns",
        json={
            "baseline_target_version_id": tv_id,
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "MOCK_AGENT_SANDBOX",
            "mutation_spec_ids": [spec_ids[0]],
            "baseline_variant_key": "refund_baseline_v1",
        },
        headers=hdr,
    ).json()
    cancelled = client.post(f"/api/v1/mutation-campaigns/{camp2['id']}/cancel", headers=hdr)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
