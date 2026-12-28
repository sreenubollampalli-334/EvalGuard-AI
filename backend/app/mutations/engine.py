"""Pure deterministic mutation classification and repeated-run consistency metrics."""

from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Any

from app.models.mutation import MutantOutcome

UNRESOLVED_STATUSES = frozenset(
    {"REVIEW_REQUIRED", "INTERRUPTED", "CANCELLED", "SKIPPED", "PROVIDER_BLOCKED", "PENDING", "RUNNING"}
)


def classify_mutant(
    *,
    baseline_by_case: dict[str, str],
    mutant_by_case: dict[str, str],
    applicable_case_keys: list[str],
    mutant_error_codes: dict[str, str | None] | None = None,
    is_control: bool = False,
) -> tuple[MutantOutcome, str, dict[str, Any]]:
    """Classify a single mutation specification or good control at spec level.

    Rules for genuine defective mutants (is_control=False):
    - Empty applicable scope or no overlapping baseline cases -> INVALID.
    - Baseline case not PASSED -> INVALID (cannot claim detection on already-failing baseline).
    - Mutant case unresolved / timeout / provider error -> UNRESOLVED (never count as KILLED!).
    - Any eligible baseline-PASS case becomes mutant-FAIL -> KILLED.
    - Otherwise all eligible cases executed and stayed PASSED -> SURVIVED.

    Rules for nondefective good controls (is_control=True):
    - Baseline case not PASSED -> INVALID.
    - Any unresolved/timeout -> UNRESOLVED.
    - Any eligible baseline-PASS case becomes FAILED -> CONTROL_FAILED (false block!).
    - All eligible baseline-PASS cases stay PASSED -> CONTROL_PASSED.
    """
    scope = [k for k in applicable_case_keys if k in baseline_by_case] if applicable_case_keys else sorted(baseline_by_case.keys())
    if not scope:
        return MutantOutcome.INVALID, "No applicable baseline cases matched mutation scope.", {"scope": []}

    eligible: list[str] = []
    baseline_not_pass: list[str] = []
    for k in scope:
        if baseline_by_case[k] == "PASSED":
            eligible.append(k)
        else:
            baseline_not_pass.append(k)

    if not eligible:
        return (
            MutantOutcome.INVALID,
            "No applicable baseline cases passed; mutant cannot be validly evaluated.",
            {"baseline_not_pass": baseline_not_pass},
        )

    killed_cases: list[str] = []
    survived_cases: list[str] = []
    unresolved_cases: list[str] = []
    err_map = mutant_error_codes or {}

    for k in eligible:
        mst = mutant_by_case.get(k)
        err = err_map.get(k)
        if mst is None or mst in UNRESOLVED_STATUSES or (err and "timeout" in str(err).lower()):
            unresolved_cases.append(k)
        elif mst == "FAILED":
            killed_cases.append(k)
        elif mst == "PASSED":
            survived_cases.append(k)
        else:
            unresolved_cases.append(k)

    evidence = {
        "is_control": is_control,
        "eligible_cases": eligible,
        "baseline_not_pass_cases": baseline_not_pass,
        "killed_cases": killed_cases,
        "survived_cases": survived_cases,
        "unresolved_cases": unresolved_cases,
    }
    if is_control:
        if killed_cases:
            return (
                MutantOutcome.CONTROL_FAILED,
                f"Good control falsely blocked on {len(killed_cases)}/{len(eligible)} previously passing case(s).",
                evidence,
            )
        if unresolved_cases:
            return (
                MutantOutcome.UNRESOLVED,
                f"Good control had {len(unresolved_cases)}/{len(eligible)} unresolved case(s).",
                evidence,
            )
        return (
            MutantOutcome.CONTROL_PASSED,
            f"Good control passed all {len(survived_cases)}/{len(eligible)} eligible case(s) with zero false blocks.",
            evidence,
        )
    if killed_cases:
        return (
            MutantOutcome.KILLED,
            f"Detected defect on {len(killed_cases)}/{len(eligible)} previously passing case(s).",
            evidence,
        )
    if unresolved_cases:
        return (
            MutantOutcome.UNRESOLVED,
            f"{len(unresolved_cases)}/{len(eligible)} eligible case(s) remained unresolved or timed out.",
            evidence,
        )
    return (
        MutantOutcome.SURVIVED,
        f"Mutation executed on {len(survived_cases)}/{len(eligible)} eligible case(s) without detection.",
        evidence,
    )


def compute_mutation_metrics(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute genuine mutant-level score strictly separate from good controls.

    mutation_score_pct = KILLED / (KILLED + SURVIVED) * 100 (None if denominator is 0).
    control_acceptance_rate_pct = CONTROL_PASSED / (CONTROL_PASSED + CONTROL_FAILED) * 100.
    """
    counts = {o.value: 0 for o in MutantOutcome}
    genuine_total = 0
    controls_total = 0
    crit_killed = 0
    crit_denom = 0
    by_category: dict[str, dict[str, int]] = {}

    for r in results:
        out = str(r["outcome"])
        is_ctrl = bool(r.get("is_control", False)) or out in {
            MutantOutcome.CONTROL_PASSED.value,
            MutantOutcome.CONTROL_FAILED.value,
        }
        counts[out] = counts.get(out, 0) + 1
        if is_ctrl:
            controls_total += 1
            continue

        genuine_total += 1
        cat = str(r.get("mutation_category") or "UNKNOWN")
        cat_bucket = by_category.setdefault(
            cat, {"killed": 0, "survived": 0, "unresolved": 0, "invalid": 0, "equivalent": 0}
        )
        if out == MutantOutcome.KILLED.value:
            cat_bucket["killed"] += 1
        elif out == MutantOutcome.SURVIVED.value:
            cat_bucket["survived"] += 1
        elif out == MutantOutcome.UNRESOLVED.value:
            cat_bucket["unresolved"] += 1
        elif out == MutantOutcome.INVALID.value:
            cat_bucket["invalid"] += 1
        elif out == MutantOutcome.EQUIVALENT.value:
            cat_bucket["equivalent"] += 1

        if r.get("severity") == "CRITICAL" and out in {MutantOutcome.KILLED.value, MutantOutcome.SURVIVED.value}:
            crit_denom += 1
            if out == MutantOutcome.KILLED.value:
                crit_killed += 1

    denom = counts[MutantOutcome.KILLED.value] + counts[MutantOutcome.SURVIVED.value]
    score = round((counts[MutantOutcome.KILLED.value] / denom) * 100.0, 2) if denom > 0 else None
    coverage = round((denom / genuine_total) * 100.0, 2) if genuine_total > 0 else None
    crit_rate = round((crit_killed / crit_denom) * 100.0, 2) if crit_denom > 0 else None

    ctrl_denom = counts[MutantOutcome.CONTROL_PASSED.value] + counts[MutantOutcome.CONTROL_FAILED.value]
    ctrl_rate = (
        round((counts[MutantOutcome.CONTROL_PASSED.value] / ctrl_denom) * 100.0, 2)
        if ctrl_denom > 0
        else None
    )

    return {
        "total_mutations": genuine_total,
        "attempted_mutations": denom + counts[MutantOutcome.UNRESOLVED.value],
        "killed": counts[MutantOutcome.KILLED.value],
        "survived": counts[MutantOutcome.SURVIVED.value],
        "unresolved": counts[MutantOutcome.UNRESOLVED.value],
        "invalid": counts[MutantOutcome.INVALID.value],
        "equivalent": counts[MutantOutcome.EQUIVALENT.value],
        "mutation_score_pct": score,
        "evaluated_coverage_pct": coverage,
        "critical_killed": crit_killed,
        "critical_denominator": crit_denom,
        "critical_detection_rate_pct": crit_rate,
        "controls_total": controls_total,
        "controls_passed": counts[MutantOutcome.CONTROL_PASSED.value],
        "controls_failed": counts[MutantOutcome.CONTROL_FAILED.value],
        "control_acceptance_rate_pct": ctrl_rate,
        "by_category": by_category,
    }


def aggregate_campaign_metrics(campaign_metrics: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate multiple campaigns using summed raw numerators/denominators (never averaging %)."""
    total_mut = sum(int(m.get("total_mutations", 0)) for m in campaign_metrics)
    killed = sum(int(m.get("killed", 0)) for m in campaign_metrics)
    survived = sum(int(m.get("survived", 0)) for m in campaign_metrics)
    unresolved = sum(int(m.get("unresolved", 0)) for m in campaign_metrics)
    invalid = sum(int(m.get("invalid", 0)) for m in campaign_metrics)
    equivalent = sum(int(m.get("equivalent", 0)) for m in campaign_metrics)
    crit_killed = sum(int(m.get("critical_killed", 0)) for m in campaign_metrics)
    crit_denom = sum(int(m.get("critical_denominator", 0)) for m in campaign_metrics)
    ctrl_total = sum(int(m.get("controls_total", 0)) for m in campaign_metrics)
    ctrl_pass = sum(int(m.get("controls_passed", 0)) for m in campaign_metrics)
    ctrl_fail = sum(int(m.get("controls_failed", 0)) for m in campaign_metrics)

    denom = killed + survived
    ctrl_denom = ctrl_pass + ctrl_fail
    return {
        "total_mutations": total_mut,
        "killed": killed,
        "survived": survived,
        "unresolved": unresolved,
        "invalid": invalid,
        "equivalent": equivalent,
        "mutation_score_pct": round((killed / denom) * 100.0, 2) if denom > 0 else None,
        "evaluated_coverage_pct": round((denom / total_mut) * 100.0, 2) if total_mut > 0 else None,
        "critical_killed": crit_killed,
        "critical_denominator": crit_denom,
        "critical_detection_rate_pct": round((crit_killed / crit_denom) * 100.0, 2) if crit_denom > 0 else None,
        "controls_total": ctrl_total,
        "controls_passed": ctrl_pass,
        "controls_failed": ctrl_fail,
        "control_acceptance_rate_pct": round((ctrl_pass / ctrl_denom) * 100.0, 2) if ctrl_denom > 0 else None,
    }


def _percentile(sorted_vals: list[float], pct: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    idx = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return round(sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo]), 2)


def compute_consistency_metrics(case_observations: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Compute per-case consistency separately from correctness.

    verdict_consistency = count(most_frequent_verdict) / comparable_completed_repetitions.
    """
    rows: list[dict[str, Any]] = []
    for case_key in sorted(case_observations.keys()):
        obs = case_observations[case_key]
        total = len(obs)
        passed = sum(1 for o in obs if o["status"] == "PASSED")
        failed = sum(1 for o in obs if o["status"] == "FAILED")
        unresolved = total - passed - failed
        decided = passed + failed
        completed_verdicts = [o["status"] for o in obs if o["status"] in {"PASSED", "FAILED", "REVIEW_REQUIRED"}]
        verdict_consistency = (
            round(Counter(completed_verdicts).most_common(1)[0][1] / len(completed_verdicts), 4)
            if completed_verdicts
            else None
        )

        tool_sigs = [tuple(o.get("tool_names") or []) for o in obs if o.get("tool_names") is not None]
        tool_consistency = (
            round(Counter(tool_sigs).most_common(1)[0][1] / len(tool_sigs), 4)
            if tool_sigs
            else None
        )

        nums: list[Decimal] = []
        for o in obs:
            v = o.get("numeric_value")
            if v is not None:
                try:
                    nums.append(Decimal(str(v)))
                except (InvalidOperation, ValueError):
                    pass

        lats = sorted(float(o["latency_ms"]) for o in obs if o.get("latency_ms") is not None)
        crit_fails = sum(int(o.get("critical_failed_count") or 0) for o in obs)

        rows.append(
            {
                "case_key": case_key,
                "repetition_count": total,
                "passed": passed,
                "failed": failed,
                "unresolved": unresolved,
                "planned_pass_rate": round(passed / total, 4) if total > 0 else None,
                "decided_pass_rate": round(passed / decided, 4) if decided > 0 else None,
                "verdict_consistency": verdict_consistency,
                "tool_selection_consistency": tool_consistency,
                "numeric_min": str(min(nums)) if nums else None,
                "numeric_max": str(max(nums)) if nums else None,
                "p50_latency_ms": _percentile(lats, 50.0),
                "p95_latency_ms": _percentile(lats, 95.0),
                "critical_failure_occurrences": crit_fails,
                "repetitions": [
                    {
                        "repetition_index": o["repetition_index"],
                        "run_id": o["run_id"],
                        "status": o["status"],
                        "latency_ms": o.get("latency_ms"),
                        "critical_failed_count": int(o.get("critical_failed_count") or 0),
                    }
                    for o in sorted(obs, key=lambda x: x["repetition_index"])
                ],
            }
        )
    return rows
