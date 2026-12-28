"""Exact match deterministic evaluator preserving explicit JSON types."""

from typing import Any

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionResult, AssertionVerdict, CaseContext, Evaluator


class ExactMatchEvaluator(Evaluator):
    rule_type = "exact_match"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "exact_match")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        params = rule_config.get("parameters") or {}
        exp = test_case.expectation_json

        expected_val = exp.get("expected_text")
        if result.target_status != "ok":
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=expected_val,
                observed=result.error_code or result.target_status,
                evidence_reference=f"target_status:{result.target_status}",
                reason=f"Target did not return an OK response ({result.target_status}).",
            )

        observed_val = result.output
        if type(observed_val) is not type(expected_val):
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=expected_val,
                observed=observed_val,
                evidence_reference="output.type",
                reason=(
                    f"Type mismatch: expected {type(expected_val).__name__} "
                    f"but observed {type(observed_val).__name__}."
                ),
            )

        case_sensitive = bool(params.get("case_sensitive", exp.get("case_sensitive", True)))
        strip_ws = bool(params.get("strip_whitespace", exp.get("strip_whitespace", True)))

        exp_cmp = expected_val
        obs_cmp = observed_val
        if isinstance(exp_cmp, str) and isinstance(obs_cmp, str):
            if strip_ws:
                exp_cmp = exp_cmp.strip()
                obs_cmp = obs_cmp.strip()
            if not case_sensitive:
                exp_cmp = exp_cmp.lower()
                obs_cmp = obs_cmp.lower()

        if obs_cmp == exp_cmp:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.PASS,
                expected=expected_val,
                observed=observed_val,
                evidence_reference="output",
                reason="Observed output matched expected value exactly.",
            )
        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.FAIL,
            expected=expected_val,
            observed=observed_val,
            evidence_reference="output",
            reason="Observed output did not match expected value.",
        )
