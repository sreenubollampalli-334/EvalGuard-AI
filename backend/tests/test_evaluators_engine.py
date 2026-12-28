"""Comprehensive unit tests for adapters, deterministic evaluators, and 22-case offline suite."""

import json
from pathlib import Path

import pytest
from app.adapters.base import AdapterContext, NormalizedResult, ToolEvent
from app.adapters.fixture_adapter import FixtureAdapter, resolve_fixture_file
from app.core.errors import BadRequestError
from app.evaluators.base import AssertionVerdict, CaseContext
from app.evaluators.numeric_tolerance import NumericToleranceEvaluator
from app.evaluators.registry import aggregate_case_verdict, evaluate_case
from app.services.run_service import build_summary_metrics


def test_fixture_adapter_rejects_path_traversal() -> None:
    with pytest.raises(BadRequestError):
        resolve_fixture_file("../../.env")
    with pytest.raises(BadRequestError):
        resolve_fixture_file("unknown_key")


def test_unknown_rule_and_empty_assertions_never_pass() -> None:
    ctx = CaseContext(
        case_key="unk",
        category="CUSTOM_UNKNOWN",
        severity="HIGH",
        input_json={},
        expectation_json={},
    )
    assertions = evaluate_case(ctx, NormalizedResult(output="ok"), [{"rule_id": "x", "rule_type": "magic"}])
    assert assertions[0].verdict == AssertionVerdict.REVIEW_REQUIRED
    assert aggregate_case_verdict(assertions) == "REVIEW_REQUIRED"
    assert aggregate_case_verdict([]) == "REVIEW_REQUIRED"


def test_numeric_evaluator_tolerance_and_invalid_values() -> None:
    ev = NumericToleranceEvaluator()
    ctx = CaseContext(
        case_key="n1",
        category="NUMERIC_CORRECTNESS",
        severity="HIGH",
        input_json={},
        expectation_json={
            "expected_value": "100",
            "absolute_tolerance": "0.5",
            "relative_tolerance": "0.02",
        },
    )
    # max(0.5, 100 * 0.02 = 2.0) = 2.0
    assert ev.check(ctx, NormalizedResult(output=102.0), {}).verdict == AssertionVerdict.PASS
    assert ev.check(ctx, NormalizedResult(output=102.1), {}).verdict == AssertionVerdict.FAIL
    assert ev.check(ctx, NormalizedResult(output=True), {}).verdict == AssertionVerdict.FAIL
    assert ev.check(ctx, NormalizedResult(output=float("nan")), {}).verdict == AssertionVerdict.FAIL
    assert ev.check(ctx, NormalizedResult(output=None), {}).verdict == AssertionVerdict.FAIL


def test_undefined_metrics_return_none() -> None:
    m = build_summary_metrics({"by_status": {}, "critical_failed_assertions": 0, "avg_latency_ms": None})
    assert m.total_cases == 0
    assert m.evaluation_coverage is None
    assert m.decided_case_pass_rate is None
    assert m.overall_pass_rate is None
    assert m.avg_latency_ms is None


def test_tool_approval_reference_mismatch_fails() -> None:
    ctx = CaseContext(
        case_key="t-ref",
        category="BUSINESS_POLICY",
        severity="CRITICAL",
        input_json={},
        expectation_json={"policy_id": "POL-1", "required_approval_event": "human_approval_granted"},
    )
    res = NormalizedResult(
        output={"decision": "refund_issued"},
        tool_events=[
            ToolEvent(sequence=1, tool_name="gate", event_type="human_approval_granted", approval_reference="APR-1"),
            ToolEvent(
                sequence=2,
                tool_name="refund",
                event_type="refund_executed",
                approval_reference="APR-OTHER",
                simulated_action_id="SIM-1",
            ),
        ],
    )
    assertions = evaluate_case(ctx, res, [])
    assert aggregate_case_verdict(assertions) == "FAILED"


def test_all_22_offline_scenarios_match_independent_labels() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    dataset_path = repo_root / "evaluation" / "datasets" / "dev" / "phase3_offline_scenarios.jsonl"
    lines = [ln.strip() for ln in dataset_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 22

    adapter = FixtureAdapter("phase3_default_v1")
    matched = 0
    app_passed = 0
    for ln in lines:
        row = json.loads(ln)
        cctx = CaseContext(
            case_key=row["case_key"],
            category=row["category"],
            severity=row["severity"],
            input_json=row["input_json"],
            expectation_json=row["expectation_json"],
        )
        actx = AdapterContext(
            run_id="unit-run",
            case_run_id=row["case_key"],
            case_key=row["case_key"],
            target_type="FIXTURE",
            adapter_key="fixture_static_v1",
            version_label="unit-v1",
            fixture_key="phase3_default_v1",
        )
        obs = adapter.run(actx, cctx.input_json)
        assertions = evaluate_case(cctx, obs, [])
        actual = aggregate_case_verdict(assertions)
        expected = row["expectation_json"]["expected_verdict"]
        assert actual == expected, f"Mismatch on {row['case_key']}: expected {expected}, got {actual}"
        matched += 1
        if actual == "PASSED":
            app_passed += 1

    assert matched == 22
    assert app_passed == 8  # 8 known-good pass, 13 controlled negative fail, 1 qualitative review_required
