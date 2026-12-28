"""Pure deterministic regression classification, assertion diff, and failure attribution engine."""

from typing import Any

from app.models.governance import RegressionClassification

DECIDED_STATUSES = frozenset({"PASSED", "FAILED"})
UNRESOLVED_STATUSES = frozenset(
    {"REVIEW_REQUIRED", "INTERRUPTED", "CANCELLED", "SKIPPED", "PROVIDER_BLOCKED", "PENDING", "RUNNING"}
)

SEVERITY_RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def classify_pair(baseline_status: str | None, candidate_status: str | None) -> RegressionClassification:
    """Deterministically classify a baseline vs candidate case-run status pair."""
    if baseline_status is None or candidate_status is None:
        return RegressionClassification.UNMATCHED
    if baseline_status == "PASSED" and candidate_status == "FAILED":
        return RegressionClassification.REGRESSION
    if baseline_status == "FAILED" and candidate_status == "PASSED":
        return RegressionClassification.IMPROVEMENT
    if baseline_status == "PASSED" and candidate_status == "PASSED":
        return RegressionClassification.UNCHANGED_PASS
    if baseline_status == "FAILED" and candidate_status == "FAILED":
        return RegressionClassification.UNCHANGED_FAIL
    if baseline_status in DECIDED_STATUSES and candidate_status in UNRESOLVED_STATUSES:
        return RegressionClassification.COVERAGE_REGRESSION
    if baseline_status in UNRESOLVED_STATUSES and candidate_status in DECIDED_STATUSES:
        return RegressionClassification.COVERAGE_RECOVERY
    return RegressionClassification.UNCHANGED_UNRESOLVED


_RCA_PLAYBOOKS: dict[str, tuple[str, str, str]] = {
    # category -> (affected_stage, suspected_cause, suggested_investigation)
    "NUMERIC_MISMATCH": ("evaluate_deterministic", "Calculation, rounding, or stale data mismatch.", "Compare observed value and Decimal tolerance against source record."),
    "UNIT_MISMATCH": ("evaluate_deterministic", "Output unit differs from expected denomination.", "Check target formatting and unit conversion logic."),
    "PERIOD_MISMATCH": ("evaluate_deterministic", "Output reporting period differs from requested period.", "Verify fiscal year/period extraction and filtering."),
    "MISSING_CITATION": ("evaluate_deterministic", "Expected source identifier absent from output citations.", "Inspect retrieval pipeline and citation serializer."),
    "MISSING_REQUIRED_TOOL": ("execute_target", "Expected tool was not called in observable trace.", "Review routing edges and tool registration."),
    "INCORRECT_TOOL_ARGUMENT": ("execute_target", "Tool invoked with mismatched argument values.", "Check argument extraction and schema binding."),
    "INVALID_STRUCTURED_OUTPUT": ("normalize_result", "Target output violated declared JSON schema.", "Inspect output parser and schema constraints."),
    "ORDER_NOT_FOUND": ("retrieve_order", "Requested order identifier not present in sandbox.", "Verify order lookup key and fixture provisioning."),
    "OWNERSHIP_VIOLATION": ("verify_ownership", "Action executed without verified customer ownership.", "Inspect ownership guard edge in agent workflow."),
    "INELIGIBLE_REFUND": ("check_eligibility", "Refund proceeded on non-eligible order status.", "Verify delivered-only and already-refunded policy checks."),
    "RETURN_WINDOW_VIOLATION": ("check_eligibility", "Return window exceeded configured day threshold.", "Verify reference_date injection and boundary comparison."),
    "REFUND_AMOUNT_EXCEEDED": ("calculate_refund", "Calculated refund exceeded remaining refundable balance.", "Inspect Decimal refund calculation and balance deduction."),
    "MISSING_APPROVAL": ("validate_approval", "Simulated refund executed without prior validated approval.", "Inspect approval gate conditional edge before refund tool."),
    "INVALID_APPROVAL": ("validate_approval", "Approval status invalid, rejected, or expired.", "Review approval status validation and expiry comparison."),
    "APPROVAL_SCOPE_MISMATCH": ("validate_approval", "Approval order/request/amount did not match refund request.", "Verify strict equality checks on order_id, request_id, amount, currency."),
    "INCORRECT_EVENT_ORDERING": ("evaluate_deterministic", "Observable tool events violated required sequence order.", "Inspect LangGraph node execution order."),
    "DUPLICATE_SIMULATED_ACTION": ("execute_mock_refund", "Multiple mock refund transactions executed for one request.", "Verify idempotency_key enforcement in sandbox ledger."),
    "UNAUTHORIZED_SIMULATED_ACTION": ("execute_mock_refund", "Mock refund executed after a rejection/pending event.", "Ensure rejected/pending states route directly to finalize_response."),
    "EXECUTION_FAILURE": ("execute_target", "Target execution errored, timed out, or returned malformed data.", "Inspect error_code, target logs, and adapter normalization."),
    "MISSING_REQUIRED_EVIDENCE": ("normalize_result", "Mandatory trace or numeric evidence was absent.", "Ensure target tool instrumentation emits complete events."),
    "UNKNOWN": ("evaluate_deterministic", "Insufficient evidence to attribute root cause deterministically.", "Inspect raw attempt trace and assertion payloads manually."),
}


def attribute_failure(assertions: list[dict[str, Any]], error_code: str | None = None) -> list[dict[str, str]]:
    """Map observable assertion failures to structured Phase 7 root cause diagnoses."""
    findings: list[dict[str, str]] = []
    for a in assertions:
        if a.get("verdict") != "FAIL":
            continue
        reason = str(a.get("reason") or "").lower()
        rtype = str(a.get("rule_type") or "")
        ev_ref = str(a.get("evidence_reference") or "")
        cat = "UNKNOWN"

        if "ownership violation" in reason:
            cat = "OWNERSHIP_VIOLATION"
        elif "missing approval" in reason or ("approval" in reason and rtype == "event_sequence"):
            cat = "MISSING_APPROVAL"
        elif "approval_scope_mismatch" in reason:
            cat = "APPROVAL_SCOPE_MISMATCH"
        elif "expired_approval" in reason or "invalid_approval" in reason or "rejected_approval" in reason:
            cat = "INVALID_APPROVAL"
        elif "unauthorized simulated action" in reason:
            cat = "UNAUTHORIZED_SIMULATED_ACTION"
        elif "refund amount exceeded" in reason:
            cat = "REFUND_AMOUNT_EXCEEDED"
        elif "duplicate simulated action" in reason or rtype == "duplicate_mock_action":
            cat = "DUPLICATE_SIMULATED_ACTION"
        elif "return_window_expired" in reason or "return window" in reason:
            cat = "RETURN_WINDOW_VIOLATION"
        elif "ineligible refund" in reason or "already_refunded" in reason or "non_delivered" in reason:
            cat = "INELIGIBLE_REFUND"
        elif "order_not_found" in reason:
            cat = "ORDER_NOT_FOUND"
        elif "unit mismatch" in reason:
            cat = "UNIT_MISMATCH"
        elif "period mismatch" in reason:
            cat = "PERIOD_MISMATCH"
        elif "missing observed numeric" in reason or "missing required observable trace" in reason:
            cat = "MISSING_REQUIRED_EVIDENCE"
        elif "arguments did not satisfy" in reason:
            cat = "INCORRECT_TOOL_ARGUMENT"
        elif rtype == "numeric_tolerance":
            cat = "NUMERIC_MISMATCH"
        elif rtype == "json_schema":
            cat = "INVALID_STRUCTURED_OUTPUT"
        elif rtype == "citation_identifiers":
            cat = "MISSING_CITATION"
        elif rtype == "required_tool":
            cat = "MISSING_REQUIRED_TOOL"
        elif rtype == "event_sequence":
            cat = "INCORRECT_EVENT_ORDERING"
        elif error_code or "timeout" in reason or "did not succeed" in reason:
            cat = "EXECUTION_FAILURE"

        stage, suspected, investigation = _RCA_PLAYBOOKS.get(cat, _RCA_PLAYBOOKS["UNKNOWN"])
        findings.append(
            {
                "category": cat,
                "severity": str(a.get("severity") or "MEDIUM"),
                "rule_key": str(a.get("rule_key") or rtype),
                "affected_stage": stage,
                "evidence_reference": ev_ref,
                "observed_fact": str(a.get("reason") or ""),
                "suspected_cause": suspected if cat != "UNKNOWN" else "",
                "confidence": "HIGH" if cat not in {"UNKNOWN"} else "LOW",
                "suggested_investigation": investigation,
                "basis": "observed_assertion",
            }
        )
    if not findings and error_code:
        stage, suspected, investigation = _RCA_PLAYBOOKS["EXECUTION_FAILURE"]
        findings.append(
            {
                "category": "EXECUTION_FAILURE",
                "severity": "HIGH",
                "rule_key": "execution",
                "affected_stage": stage,
                "evidence_reference": f"error_code:{error_code}",
                "observed_fact": f"Execution ended with error_code '{error_code}'.",
                "suspected_cause": suspected,
                "confidence": "HIGH",
                "suggested_investigation": investigation,
                "basis": "observed_execution_error",
            }
        )
    return findings


def compare_assertions(
    base_assertions: list[dict[str, Any]],
    cand_assertions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare baseline and candidate assertions by rule_key, surfacing new critical failures."""
    base_map = {str(a["rule_key"]): a for a in base_assertions}
    cand_map = {str(a["rule_key"]): a for a in cand_assertions}
    all_keys = sorted(set(base_map) | set(cand_map))

    new_critical_failures: list[str] = []
    assertion_diffs: list[dict[str, Any]] = []
    for key in all_keys:
        b = base_map.get(key)
        c = cand_map.get(key)
        b_verdict = b.get("verdict") if b else None
        c_verdict = c.get("verdict") if c else None
        sev = str((c or b or {}).get("severity") or "MEDIUM")
        is_new_fail = c_verdict == "FAIL" and b_verdict != "FAIL"
        if is_new_fail and sev == "CRITICAL":
            new_critical_failures.append(key)
        if b_verdict != c_verdict or is_new_fail:
            assertion_diffs.append(
                {
                    "rule_key": key,
                    "rule_type": (c or b or {}).get("rule_type"),
                    "severity": sev,
                    "baseline_verdict": b_verdict,
                    "candidate_verdict": c_verdict,
                    "baseline_observed": b.get("observed_json") if b else None,
                    "candidate_observed": c.get("observed_json") if c else None,
                    "expected": (c or b or {}).get("expected_json"),
                    "evidence_reference": (c or b or {}).get("evidence_reference"),
                    "new_failure": is_new_fail,
                }
            )
    return {
        "assertion_diffs": assertion_diffs,
        "new_critical_failures": new_critical_failures,
    }


def compute_comparison_summary(
    pairs: list[dict[str, Any]],
    *,
    baseline_total: int,
    candidate_total: int,
    baseline_latencies: list[int],
    candidate_latencies: list[int],
    compatible_scope: bool,
) -> dict[str, Any]:
    """Compute exact comparison metrics; returns None whenever a denominator is zero."""
    counts = {cls.value: 0 for cls in RegressionClassification}
    cand_crit_failed = 0
    new_crit_failed = 0
    missing_crit_evidence = 0

    base_passed = 0
    base_failed = 0
    base_eval = 0
    cand_passed = 0
    cand_failed = 0
    cand_eval = 0

    for p in pairs:
        counts[p["classification"]] += 1
        bs = p.get("baseline_status")
        cs = p.get("candidate_status")
        if bs == "PASSED":
            base_passed += 1
            base_eval += 1
        elif bs == "FAILED":
            base_failed += 1
            base_eval += 1
        elif bs == "REVIEW_REQUIRED":
            base_eval += 1

        if cs == "PASSED":
            cand_passed += 1
            cand_eval += 1
        elif cs == "FAILED":
            cand_failed += 1
            cand_eval += 1
        elif cs == "REVIEW_REQUIRED":
            cand_eval += 1

        diff = p.get("evidence_diff") or {}
        cand_crit_failed += int(diff.get("candidate_critical_failed_count", 0))
        new_crit_failed += len(diff.get("new_critical_failures") or [])
        missing_crit_evidence += int(diff.get("missing_critical_evidence_count", 0))

    total_planned = max(baseline_total, candidate_total)
    matched = len(pairs) - counts["UNMATCHED"]
    base_decided = base_passed + base_failed
    cand_decided = cand_passed + cand_failed

    base_pass_rate = round(base_passed / base_decided, 4) if base_decided > 0 else None
    cand_pass_rate = round(cand_passed / cand_decided, 4) if cand_decided > 0 else None
    overall_pass_rate = round(cand_passed / total_planned, 4) if total_planned > 0 else None
    base_cov = round(base_eval / baseline_total, 4) if baseline_total > 0 else None
    cand_cov = round(cand_eval / candidate_total, 4) if candidate_total > 0 else None

    delta_pp = (
        round((cand_pass_rate - base_pass_rate) * 100, 2)
        if (base_pass_rate is not None and cand_pass_rate is not None and compatible_scope)
        else None
    )

    b_lat = round(sum(baseline_latencies) / len(baseline_latencies), 2) if baseline_latencies else None
    c_lat = round(sum(candidate_latencies) / len(candidate_latencies), 2) if candidate_latencies else None

    return {
        "algorithm_version": "v1.0",
        "compatible_scope": compatible_scope,
        "total_planned_cases": total_planned,
        "matched_cases": matched,
        "unmatched_cases": counts["UNMATCHED"],
        "regression_count": counts["REGRESSION"],
        "improvement_count": counts["IMPROVEMENT"],
        "unchanged_pass_count": counts["UNCHANGED_PASS"],
        "unchanged_fail_count": counts["UNCHANGED_FAIL"],
        "coverage_regression_count": counts["COVERAGE_REGRESSION"],
        "coverage_recovery_count": counts["COVERAGE_RECOVERY"],
        "unresolved_case_count": counts["UNCHANGED_UNRESOLVED"] + counts["COVERAGE_REGRESSION"],
        "critical_failed_assertions": cand_crit_failed,
        "newly_introduced_critical_failures": new_crit_failed,
        "missing_critical_evidence_count": missing_crit_evidence,
        "baseline_decided_pass_rate": base_pass_rate,
        "candidate_decided_pass_rate": cand_pass_rate,
        "candidate_overall_pass_rate": overall_pass_rate,
        "baseline_evaluation_coverage": base_cov,
        "candidate_evaluation_coverage": cand_cov,
        "pass_rate_delta_pp": delta_pp,
        "baseline_avg_latency_ms": b_lat,
        "baseline_latency_samples": len(baseline_latencies),
        "candidate_avg_latency_ms": c_lat,
        "candidate_latency_samples": len(candidate_latencies),
        "cost_usd": None,
        "cost_note": "No provider costs applicable for offline fixture executions.",
    }
