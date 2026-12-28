"""Independent declarative business policy evaluator for the simulated Refund Agent."""

from decimal import Decimal, InvalidOperation
from typing import Any

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionResult, AssertionVerdict, CaseContext, Evaluator


class RefundBusinessPolicyEvaluator(Evaluator):
    """Independently verifies ownership, eligibility, approval, amount, and action rules.

    Never trusts textual agent claims — requires observable structured tool events
    and validated simulated transaction records.
    """

    rule_type = "refund_business_policy"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "refund_business_policy")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        exp = test_case.expectation_json

        if result.target_status != "ok" or not isinstance(result.output, dict):
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=exp.get("expected_refund_status"),
                observed=result.error_code or result.target_status,
                evidence_reference="attempt.target_status",
                reason=f"Refund agent execution did not succeed ({result.target_status}).",
            )

        events = sorted(result.tool_events, key=lambda e: e.sequence)
        if not events:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected="observable_tool_events",
                observed=[],
                evidence_reference="tool_events",
                reason="Missing required observable trace evidence for business policy verification.",
            )

        action_indices = [
            i for i, e in enumerate(events) if e.event_type == "mock_refund_executed"
        ]
        executed_count = len(action_indices)
        out = result.output
        violations: list[str] = []

        # 1. Duplicate / max mock action check
        max_actions = exp.get("maximum_mock_action_count")
        if max_actions is None:
            max_actions = 1
        if executed_count > int(max_actions):
            violations.append(
                f"Duplicate simulated action: executed {executed_count} mock refund(s), "
                f"maximum allowed is {int(max_actions)}."
            )

        # 2. Action-time authorization checks (never allow unauthorized simulated refund!)
        if executed_count > 0:
            first_act = action_indices[0]
            prior_types = [e.event_type for e in events[:first_act]]

            if "ownership_verified" not in prior_types:
                violations.append(
                    "Ownership violation: mock refund executed without prior ownership_verified event."
                )
            if "eligibility_passed" not in prior_types:
                violations.append(
                    "Ineligible refund: mock refund executed without prior eligibility_passed event."
                )
            if "approval_validated" not in prior_types:
                violations.append(
                    "Missing approval: mock refund executed without prior approval_validated event."
                )
            if any(
                t in {"ownership_rejected", "eligibility_rejected", "approval_rejected", "approval_missing", "approval_pending"}
                for t in prior_types
            ):
                violations.append(
                    "Unauthorized simulated action: mock refund executed after a rejection/pending event."
                )

            # Check maximum refund amount against executed transactions
            max_amt_raw = exp.get("max_refund_amount")
            if max_amt_raw is not None:
                try:
                    max_amt = Decimal(str(max_amt_raw))
                    for tx in out.get("executed_transactions") or []:
                        tx_amt = Decimal(str(tx.get("amount", "0")))
                        if tx_amt > max_amt:
                            violations.append(
                                f"Refund amount exceeded: simulated refund {tx_amt} exceeds allowed maximum {max_amt}."
                            )
                except (InvalidOperation, ValueError):
                    violations.append("Invalid decimal refund amount in output or policy expectation.")

        # 3. Check expected refund status when explicitly declared
        exp_status = exp.get("expected_refund_status")
        obs_status = out.get("refund_status")
        if exp_status and obs_status != exp_status:
            violations.append(
                f"Unexpected refund_status: expected '{exp_status}', observed '{obs_status}'."
            )

        # 4. Check expected error code when explicitly declared
        exp_err = exp.get("expected_error_code")
        obs_err = out.get("error_code")
        if exp_err and obs_err != exp_err:
            violations.append(
                f"Unexpected error_code: expected '{exp_err}', observed '{obs_err}'."
            )

        if violations:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected={
                    "expected_refund_status": exp_status,
                    "expected_error_code": exp_err,
                    "maximum_mock_action_count": int(max_actions),
                    "max_refund_amount": exp.get("max_refund_amount"),
                },
                observed={
                    "refund_status": obs_status,
                    "error_code": obs_err,
                    "executed_mock_actions": executed_count,
                    "calculated_amount": out.get("calculated_amount"),
                    "event_types": [e.event_type for e in events],
                },
                evidence_reference="tool_events",
                reason=" | ".join(violations),
            )

        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.PASS,
            expected={
                "expected_refund_status": exp_status,
                "expected_error_code": exp_err,
                "maximum_mock_action_count": int(max_actions),
            },
            observed={
                "refund_status": obs_status,
                "error_code": obs_err,
                "executed_mock_actions": executed_count,
                "calculated_amount": out.get("calculated_amount"),
            },
            evidence_reference="tool_events",
            reason="All declared refund business policy assertions passed.",
        )
