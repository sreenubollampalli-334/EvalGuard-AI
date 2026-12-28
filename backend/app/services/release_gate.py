"""Pure deterministic release gate engine. Critical failures can never be overridden."""

from typing import Any

from app.models.governance import GateRecommendation


def evaluate_release_gate(
    *,
    summary: dict[str, Any],
    policy: dict[str, Any],
    unresolved_review_count: int,
) -> tuple[GateRecommendation, list[dict[str, str]]]:
    """Evaluate a comparison summary against an immutable release policy."""
    reasons: list[dict[str, str]] = []
    has_blocker = False
    needs_review = False

    if not summary.get("compatible_scope", False) or summary.get("unmatched_cases", 0) > 0:
        has_blocker = True
        reasons.append(
            {
                "rule": "comparison_scope",
                "status": "FAIL",
                "message": "Comparison contains unmatched cases or incompatible scope.",
            }
        )

    crit_failed = int(summary.get("critical_failed_assertions", 0))
    if crit_failed > 0:
        has_blocker = True
        reasons.append(
            {
                "rule": "critical_failure_gate",
                "status": "FAIL",
                "message": f"Candidate has {crit_failed} critical failed assertion(s).",
            }
        )

    missing_crit = int(summary.get("missing_critical_evidence_count", 0))
    if missing_crit > 0:
        has_blocker = True
        reasons.append(
            {
                "rule": "missing_critical_evidence",
                "status": "FAIL",
                "message": f"Candidate has {missing_crit} missing critical evidence check(s).",
            }
        )

    min_cov = float(policy.get("min_evaluation_coverage", 1.0))
    cand_cov = summary.get("candidate_evaluation_coverage")
    if cand_cov is None or float(cand_cov) < min_cov:
        has_blocker = True
        reasons.append(
            {
                "rule": "min_evaluation_coverage",
                "status": "FAIL",
                "message": f"Candidate coverage {cand_cov} is below required {min_cov}.",
            }
        )
    else:
        reasons.append(
            {
                "rule": "min_evaluation_coverage",
                "status": "PASS",
                "message": f"Candidate coverage {cand_cov} meets required {min_cov}.",
            }
        )

    max_reg = int(policy.get("max_regressions", 0))
    reg_count = int(summary.get("regression_count", 0))
    if reg_count > max_reg:
        has_blocker = True
        reasons.append(
            {
                "rule": "max_regressions",
                "status": "FAIL",
                "message": f"Found {reg_count} regression(s), exceeding limit {max_reg}.",
            }
        )
    else:
        reasons.append(
            {
                "rule": "max_regressions",
                "status": "PASS",
                "message": f"Regressions ({reg_count}) within limit ({max_reg}).",
            }
        )

    min_pass = float(policy.get("min_decided_pass_rate", 0.9))
    cand_pass = summary.get("candidate_decided_pass_rate")
    if cand_pass is None or float(cand_pass) < min_pass:
        has_blocker = True
        reasons.append(
            {
                "rule": "min_decided_pass_rate",
                "status": "FAIL",
                "message": f"Candidate decided pass rate {cand_pass} is below required {min_pass}.",
            }
        )
    else:
        reasons.append(
            {
                "rule": "min_decided_pass_rate",
                "status": "PASS",
                "message": f"Candidate decided pass rate {cand_pass} meets required {min_pass}.",
            }
        )

    if policy.get("require_human_review_for_unresolved", True) and unresolved_review_count > 0:
        needs_review = True
        reasons.append(
            {
                "rule": "unresolved_human_review",
                "status": "REVIEW_NEEDED",
                "message": f"{unresolved_review_count} unresolved case(s) require human review.",
            }
        )

    if has_blocker:
        return GateRecommendation.NO_GO, reasons
    if needs_review:
        return GateRecommendation.REVIEW_NEEDED, reasons
    return GateRecommendation.ELIGIBLE, reasons
