"""Unit tests for Phase 5 deterministic comparison engine, failure attribution, and release gate."""

from app.models.governance import GateRecommendation, RegressionClassification
from app.services.comparison_engine import (
    attribute_failure,
    classify_pair,
    compare_assertions,
    compute_comparison_summary,
)
from app.services.release_gate import evaluate_release_gate


def test_all_regression_classifications() -> None:
    assert classify_pair("PASSED", "FAILED") == RegressionClassification.REGRESSION
    assert classify_pair("FAILED", "PASSED") == RegressionClassification.IMPROVEMENT
    assert classify_pair("PASSED", "PASSED") == RegressionClassification.UNCHANGED_PASS
    assert classify_pair("FAILED", "FAILED") == RegressionClassification.UNCHANGED_FAIL
    assert classify_pair("PASSED", "INTERRUPTED") == RegressionClassification.COVERAGE_REGRESSION
    assert classify_pair("REVIEW_REQUIRED", "PASSED") == RegressionClassification.COVERAGE_RECOVERY
    assert classify_pair("REVIEW_REQUIRED", "REVIEW_REQUIRED") == RegressionClassification.UNCHANGED_UNRESOLVED
    assert classify_pair(None, "PASSED") == RegressionClassification.UNMATCHED


def test_assertion_level_new_critical_failure_detected_on_unchanged_fail() -> None:
    base = [
        {"rule_key": "r1", "rule_type": "numeric_tolerance", "severity": "HIGH", "verdict": "FAIL", "observed_json": 1},
        {"rule_key": "r2", "rule_type": "event_sequence", "severity": "CRITICAL", "verdict": "PASS", "observed_json": "ok"},
    ]
    cand = [
        {"rule_key": "r1", "rule_type": "numeric_tolerance", "severity": "HIGH", "verdict": "FAIL", "observed_json": 1},
        {"rule_key": "r2", "rule_type": "event_sequence", "severity": "CRITICAL", "verdict": "FAIL", "observed_json": "missing"},
    ]
    diff = compare_assertions(base, cand)
    assert diff["new_critical_failures"] == ["r2"]


def test_failure_attribution_and_unknown_fallback() -> None:
    attrs = attribute_failure(
        [
            {"rule_key": "u", "rule_type": "numeric_tolerance", "severity": "HIGH", "verdict": "FAIL", "reason": "Unit mismatch: expected USD, observed EUR"},
            {"rule_key": "p", "rule_type": "event_sequence", "severity": "CRITICAL", "verdict": "FAIL", "reason": "Simulated action executed without required approval event"},
            {"rule_key": "z", "rule_type": "custom", "severity": "LOW", "verdict": "FAIL", "reason": "Something unexpected"},
        ]
    )
    cats = [a["category"] for a in attrs]
    assert cats == ["UNIT_MISMATCH", "MISSING_APPROVAL", "UNKNOWN"]


def test_zero_denominator_metrics_return_none() -> None:
    summary = compute_comparison_summary(
        [],
        baseline_total=0,
        candidate_total=0,
        baseline_latencies=[],
        candidate_latencies=[],
        compatible_scope=True,
    )
    assert summary["baseline_decided_pass_rate"] is None
    assert summary["candidate_decided_pass_rate"] is None
    assert summary["pass_rate_delta_pp"] is None
    assert summary["cost_usd"] is None


def test_release_gate_rules() -> None:
    policy = {
        "min_evaluation_coverage": 1.0,
        "min_decided_pass_rate": 0.9,
        "max_regressions": 0,
        "require_human_review_for_unresolved": True,
    }
    ok_summary = {
        "compatible_scope": True,
        "unmatched_cases": 0,
        "critical_failed_assertions": 0,
        "missing_critical_evidence_count": 0,
        "candidate_evaluation_coverage": 1.0,
        "regression_count": 0,
        "candidate_decided_pass_rate": 1.0,
    }
    assert evaluate_release_gate(summary=ok_summary, policy=policy, unresolved_review_count=0)[0] == GateRecommendation.ELIGIBLE
    assert evaluate_release_gate(summary=ok_summary, policy=policy, unresolved_review_count=1)[0] == GateRecommendation.REVIEW_NEEDED
    assert evaluate_release_gate(summary={**ok_summary, "critical_failed_assertions": 1}, policy=policy, unresolved_review_count=0)[0] == GateRecommendation.NO_GO
    assert evaluate_release_gate(summary={**ok_summary, "candidate_evaluation_coverage": 0.5}, policy=policy, unresolved_review_count=0)[0] == GateRecommendation.NO_GO
    assert evaluate_release_gate(summary={**ok_summary, "regression_count": 1}, policy=policy, unresolved_review_count=0)[0] == GateRecommendation.NO_GO
