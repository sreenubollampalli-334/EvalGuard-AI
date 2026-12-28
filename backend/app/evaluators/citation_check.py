"""Deterministic citation identifier evaluator.

NOTE: Validates citation identifier presence/membership only. It does NOT verify
semantic claim support or RAG groundedness (planned for Phase 9).
"""

from typing import Any

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionResult, AssertionVerdict, CaseContext, Evaluator


class CitationIdentifierEvaluator(Evaluator):
    rule_type = "citation_identifiers"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "citation_identifiers")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        exp = test_case.expectation_json

        if result.target_status != "ok":
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=exp.get("required_citation_ids"),
                observed=result.error_code or result.target_status,
                evidence_reference=f"target_status:{result.target_status}",
                reason=f"Target execution failed ({result.target_status}).",
            )

        observed_ids = sorted({str(c).strip() for c in result.citation_ids if str(c).strip()})
        required_ids = sorted({str(c).strip() for c in (exp.get("required_citation_ids") or []) if str(c).strip()})
        allowed_ids_raw = exp.get("allowed_citation_ids")
        require_non_empty = bool(exp.get("require_non_empty", True))

        if require_non_empty and not observed_ids:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected={"required_citation_ids": required_ids, "require_non_empty": True},
                observed={"citation_ids": []},
                evidence_reference="citation_ids",
                reason="Missing required citation identifiers.",
            )

        missing = sorted(set(required_ids) - set(observed_ids))
        if missing:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected={"required_citation_ids": required_ids},
                observed={"citation_ids": observed_ids, "missing": missing},
                evidence_reference="citation_ids",
                reason=f"Missing required citation identifier(s): {', '.join(missing)}.",
            )

        if allowed_ids_raw is not None:
            allowed_set = {str(c).strip() for c in allowed_ids_raw if str(c).strip()}
            unexpected = sorted(set(observed_ids) - allowed_set)
            if unexpected:
                return AssertionResult(
                    rule_key=rule_key,
                    rule_type=self.rule_type,
                    severity=severity,
                    verdict=AssertionVerdict.FAIL,
                    expected={"allowed_citation_ids": sorted(allowed_set)},
                    observed={"citation_ids": observed_ids, "unexpected": unexpected},
                    evidence_reference="citation_ids",
                    reason=f"Unexpected citation identifier(s): {', '.join(unexpected)}.",
                )

        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.PASS,
            expected={"required_citation_ids": required_ids},
            observed={"citation_ids": observed_ids},
            evidence_reference="citation_ids",
            reason="Citation identifiers validated (note: identifier check only, not semantic grounding).",
        )
