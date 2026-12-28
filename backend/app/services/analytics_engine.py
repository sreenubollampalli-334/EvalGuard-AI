"""Pure deterministic cost estimation, budget admission, and latency analytics helpers."""

from decimal import Decimal
from typing import Any


def estimate_cost_usd(
    *,
    input_tokens: int | None,
    output_tokens: int | None,
    input_price_per_million: Decimal | None,
    output_price_per_million: Decimal | None,
) -> tuple[Decimal | None, str]:
    """Calculate estimated cost from actual tokens and pinned rate card.

    Distinguishes ESTIMATED, UNKNOWN_PRICING, and MISSING_USAGE honestly.
    Never fabricates $0.00 when pricing or usage is missing.
    """
    if input_tokens is None or output_tokens is None:
        return None, "MISSING_USAGE"
    if input_price_per_million is None or output_price_per_million is None:
        return None, "UNKNOWN_PRICING"
    million = Decimal("1000000")
    cost = (
        (Decimal(input_tokens) / million) * Decimal(str(input_price_per_million))
        + (Decimal(output_tokens) / million) * Decimal(str(output_price_per_million))
    ).quantize(Decimal("0.00000001"))
    return cost, "ESTIMATED"


def check_budget_admission(
    *,
    planned_cases: int,
    max_model_calls: int,
    planned_judge_calls: int,
    max_judge_calls: int,
    estimated_input_tokens: int,
    max_input_tokens: int,
    estimated_output_tokens: int,
    max_output_tokens: int,
    estimated_cost_usd: Decimal | None,
    max_run_cost_usd: Decimal,
    execution_mode: str = "PAID_LIVE",
    is_live_paid: bool | None = None,
    free_quota_verified: bool = False,
    allow_unknown_cost: bool = False,
) -> tuple[bool, list[str]]:
    """Server-side pre-dispatch budget admission guard.

    Execution modes:
    - OFFLINE_SIMULATION: dry-run estimate only; no external dispatch, cost limit informational.
    - VERIFIED_FREE_QUOTA: requires server-verified free-quota authorization (``free_quota_verified=True``).
    - PAID_LIVE (safe default): strictly enforces ``max_run_cost_usd`` and blocks unknown pricing
      unless ``allow_unknown_cost=True`` is explicitly authorized server-side.

    ``is_live_paid=False`` never downgrades or bypasses PAID_LIVE enforcement.
    """
    violations: list[str] = []
    if planned_cases > max_model_calls:
        violations.append(
            f"Planned model calls ({planned_cases}) exceed max_model_calls ({max_model_calls})."
        )
    if planned_judge_calls > max_judge_calls:
        violations.append(
            f"Planned judge calls ({planned_judge_calls}) exceed max_judge_calls ({max_judge_calls})."
        )
    if estimated_input_tokens > max_input_tokens:
        violations.append(
            f"Estimated input tokens ({estimated_input_tokens}) exceed limit ({max_input_tokens})."
        )
    if estimated_output_tokens > max_output_tokens:
        violations.append(
            f"Estimated output tokens ({estimated_output_tokens}) exceed limit ({max_output_tokens})."
        )

    effective_mode = execution_mode
    if effective_mode == "OFFLINE_SIMULATION":
        return len(violations) == 0, violations

    if effective_mode == "VERIFIED_FREE_QUOTA":
        if not free_quota_verified:
            violations.append(
                "Free-quota execution requires server-verified zero-cost authorization; "
                "client requests cannot bypass paid budget checks."
            )
        return len(violations) == 0, violations

    # PAID_LIVE (and any unknown mode fails closed to PAID_LIVE)
    _ = is_live_paid  # Explicitly ignored for bypass resistance.
    if estimated_cost_usd is None:
        if not allow_unknown_cost:
            violations.append(
                "Estimated cost cannot be established without a verified rate card; paid execution blocked."
            )
    elif estimated_cost_usd > max_run_cost_usd:
        violations.append(
            f"Estimated cost ${estimated_cost_usd} exceeds max_run_cost_usd ${max_run_cost_usd}."
        )
    return len(violations) == 0, violations


def _percentile(sorted_vals: list[float], pct: float) -> float | None:
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 2)
    idx = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    return round(sorted_vals[lo] + (idx - lo) * (sorted_vals[hi] - sorted_vals[lo]), 2)


def compute_latency_stats(latencies_ms: list[int | float]) -> dict[str, Any]:
    """Compute descriptive latency metrics with explicit small-sample warning."""
    if not latencies_ms:
        return {
            "sample_count": 0,
            "min_ms": None,
            "max_ms": None,
            "mean_ms": None,
            "p50_ms": None,
            "p95_ms": None,
            "small_sample_warning": False,
        }
    vals = sorted(float(v) for v in latencies_ms)
    return {
        "sample_count": len(vals),
        "min_ms": round(vals[0], 2),
        "max_ms": round(vals[-1], 2),
        "mean_ms": round(sum(vals) / len(vals), 2),
        "p50_ms": _percentile(vals, 50.0),
        "p95_ms": _percentile(vals, 95.0),
        "small_sample_warning": len(vals) < 20,
    }
