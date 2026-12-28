"""Decimal-precision numeric tolerance evaluator.

Tolerance policy:
  permitted_tolerance = max(absolute_tolerance, abs(expected_value) * relative_tolerance)
  PASS iff abs(observed_value - expected_value) <= permitted_tolerance
Handles expected == 0 safely (relative term equals 0). Rejects booleans, NaN, Infinity,
negative tolerances, missing values, unit mismatches, and period mismatches.
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionResult, AssertionVerdict, CaseContext, Evaluator


def _parse_strict_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float, str, Decimal)):
        try:
            d = Decimal(str(value))
        except (InvalidOperation, ValueError):
            return None
        return d if d.is_finite() else None
    return None


class NumericToleranceEvaluator(Evaluator):
    rule_type = "numeric_tolerance"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "numeric_tolerance")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        params = rule_config.get("parameters") or {}
        exp = test_case.expectation_json

        if result.target_status != "ok":
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=exp.get("expected_value"),
                observed=result.error_code or result.target_status,
                evidence_reference=f"target_status:{result.target_status}",
                reason=f"Target execution did not succeed ({result.target_status}).",
            )

        expected_val = _parse_strict_decimal(exp.get("expected_value"))
        if expected_val is None:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.REVIEW_REQUIRED,
                expected=exp.get("expected_value"),
                observed=None,
                evidence_reference="expectation.expected_value",
                reason="Expected value is missing or not a valid finite decimal.",
            )

        abs_tol_raw = exp.get("absolute_tolerance", params.get("default_tolerance", "0"))
        abs_tol = _parse_strict_decimal(abs_tol_raw)
        if abs_tol is None or abs_tol < 0:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.REVIEW_REQUIRED,
                expected=str(abs_tol_raw),
                observed=None,
                evidence_reference="expectation.absolute_tolerance",
                reason="absolute_tolerance is invalid or negative.",
            )

        rel_tol_raw = exp.get("relative_tolerance")
        rel_tol = Decimal("0")
        if rel_tol_raw is not None:
            parsed_rel = _parse_strict_decimal(rel_tol_raw)
            if parsed_rel is None or parsed_rel < 0:
                return AssertionResult(
                    rule_key=rule_key,
                    rule_type=self.rule_type,
                    severity=severity,
                    verdict=AssertionVerdict.REVIEW_REQUIRED,
                    expected=str(rel_tol_raw),
                    observed=None,
                    evidence_reference="expectation.relative_tolerance",
                    reason="relative_tolerance is invalid or negative.",
                )
            rel_tol = parsed_rel

        # Extract observed numeric value (supports scalar or dict with value/final_total/result).
        obs_dict = result.output if isinstance(result.output, dict) else None
        raw_obs = (
            obs_dict.get("value", obs_dict.get("final_total", obs_dict.get("result")))
            if obs_dict is not None
            else result.output
        )

        # Unit check when expected specifies a unit.
        exp_unit = exp.get("unit")
        if exp_unit is not None and obs_dict is not None:
            obs_unit = obs_dict.get("unit")
            if obs_unit is not None and str(obs_unit).strip() != str(exp_unit).strip():
                return AssertionResult(
                    rule_key=rule_key,
                    rule_type=self.rule_type,
                    severity=severity,
                    verdict=AssertionVerdict.FAIL,
                    expected={"value": str(expected_val), "unit": exp_unit},
                    observed={"value": str(raw_obs), "unit": obs_unit},
                    evidence_reference="output.unit",
                    reason=f"Unit mismatch: expected '{exp_unit}', observed '{obs_unit}'.",
                )

        # Period check when expected specifies a fiscal/reporting period.
        exp_period = exp.get("period")
        if exp_period is not None and obs_dict is not None:
            obs_period = obs_dict.get("period")
            if obs_period is not None and str(obs_period).strip() != str(exp_period).strip():
                return AssertionResult(
                    rule_key=rule_key,
                    rule_type=self.rule_type,
                    severity=severity,
                    verdict=AssertionVerdict.FAIL,
                    expected={"value": str(expected_val), "period": exp_period},
                    observed={"value": str(raw_obs), "period": obs_period},
                    evidence_reference="output.period",
                    reason=f"Period mismatch: expected '{exp_period}', observed '{obs_period}'.",
                )

        if raw_obs is None:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=str(expected_val),
                observed=None,
                evidence_reference="output.value",
                reason="Missing observed numeric value.",
            )

        observed_val = _parse_strict_decimal(raw_obs)
        if observed_val is None:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=str(expected_val),
                observed=raw_obs,
                evidence_reference="output.value",
                reason="Observed value is not a valid finite number (booleans, NaN, Infinity rejected).",
            )

        permitted_tol = max(abs_tol, abs(expected_val) * rel_tol)
        diff = abs(observed_val - expected_val)

        if diff <= permitted_tol:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.PASS,
                expected={
                    "value": str(expected_val),
                    "permitted_tolerance": str(permitted_tol),
                    "unit": exp_unit,
                    "period": exp_period,
                },
                observed={"value": str(observed_val), "difference": str(diff)},
                evidence_reference="output.value",
                reason=f"Observed {observed_val} is within tolerance {permitted_tol} of {expected_val}.",
            )
        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.FAIL,
            expected={
                "value": str(expected_val),
                "permitted_tolerance": str(permitted_tol),
                "unit": exp_unit,
                "period": exp_period,
            },
            observed={"value": str(observed_val), "difference": str(diff)},
            evidence_reference="output.value",
            reason=f"Observed {observed_val} differs from {expected_val} by {diff} (> tolerance {permitted_tol}).",
        )
