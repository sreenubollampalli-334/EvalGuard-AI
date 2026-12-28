"""Phase 13 challenge dataset integrity and deterministic boundary checks."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionVerdict, CaseContext
from app.evaluators.numeric_tolerance import NumericToleranceEvaluator
from app.services.release_gate import evaluate_release_gate

CHALLENGE_PATH = (
    Path(__file__).resolve().parents[2]
    / "evaluation"
    / "datasets"
    / "holdout"
    / "phase13_challenge_v1.jsonl"
)


def test_phase13_challenge_dataset_integrity_and_boundary_checks() -> None:
    raw = CHALLENGE_PATH.read_bytes()
    sha256 = hashlib.sha256(raw).hexdigest()
    assert len(sha256) == 64

    lines = [ln for ln in raw.decode("utf-8").splitlines() if ln.strip()]
    assert len(lines) == 8
    rows = [json.loads(ln) for ln in lines]
    keys = [r["case_key"] for r in rows]
    assert len(set(keys)) == 8
    for r in rows:
        assert r["input_json"]["provenance"] == "phase13_challenge_synthetic_unreviewed"

    # CHAL-01 numeric boundary: exact upper tolerance passes, just outside fails.
    ev = NumericToleranceEvaluator()
    ctx = CaseContext(
        case_key="CHAL-01-NUM-BOUNDARY",
        category="NUMERIC",
        severity="HIGH",
        input_json=rows[0]["input_json"],
        expectation_json={"expected_value": 12.5, "absolute_tolerance": 0.05, "unit": "%"},
    )
    res_in = NormalizedResult(output={"value": 12.55, "unit": "%"}, target_status="ok")
    assert ev.check(ctx, res_in, {}).verdict == AssertionVerdict.PASS

    res_out = NormalizedResult(output={"value": 12.56, "unit": "%"}, target_status="ok")
    assert ev.check(ctx, res_out, {}).verdict == AssertionVerdict.FAIL

    # CHAL-07 incomplete coverage blocks release gate even with 100% decided pass rate.
    rec, reasons = evaluate_release_gate(
        policy={
            "min_evaluation_coverage": 1.0,
            "min_decided_pass_rate": 1.0,
            "max_regressions": 0,
            "block_on_critical_failure": True,
            "block_on_missing_critical_evidence": True,
            "require_human_review_for_unresolved": True,
        },
        summary={
            "compatible_scope": True,
            "unmatched_cases": 1,
            "matched_cases": 7,
            "total_cases": 8,
            "regression_count": 0,
            "missing_critical_evidence_count": 0,
            "incomplete_count": 1,
            "unresolved_count": 0,
            "critical_failed_assertions": 0,
            "evaluation_coverage": 0.875,
            "decided_case_pass_rate": 1.0,
        },
        unresolved_review_count=0,
    )
    assert rec.value in {"NO_GO", "REVIEW_NEEDED"}
    assert len(reasons) >= 1
    assert Decimal("12.55") - Decimal("12.50") == Decimal("0.05")
