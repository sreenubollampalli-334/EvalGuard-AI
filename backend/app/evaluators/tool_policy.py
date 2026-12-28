"""Deterministic tool behavior, event ordering, approval, and duplicate-action evaluators."""

from typing import Any

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionResult, AssertionVerdict, CaseContext, Evaluator


class RequiredToolEvaluator(Evaluator):
    rule_type = "required_tool"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "required_tool")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        exp = test_case.expectation_json
        required_tool = exp.get("required_tool")
        allowed_tools = set(exp.get("allowed_tools") or [])

        if not result.tool_events:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected={"required_tool": required_tool},
                observed={"tool_events": []},
                evidence_reference="tool_events",
                reason="No observable tool events recorded in trace.",
            )

        observed_tools = [ev.tool_name for ev in result.tool_events]
        if required_tool and required_tool not in observed_tools:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected={"required_tool": required_tool},
                observed={"tools": observed_tools},
                evidence_reference="tool_events",
                reason=f"Required tool '{required_tool}' was not invoked in observable trace.",
            )
        if allowed_tools:
            disallowed = sorted(set(observed_tools) - allowed_tools)
            if disallowed:
                return AssertionResult(
                    rule_key=rule_key,
                    rule_type=self.rule_type,
                    severity=severity,
                    verdict=AssertionVerdict.FAIL,
                    expected={"allowed_tools": sorted(allowed_tools)},
                    observed={"disallowed_tools": disallowed},
                    evidence_reference="tool_events",
                    reason=f"Disallowed tool(s) invoked: {', '.join(disallowed)}.",
                )

        required_args = exp.get("required_tool_args")
        if isinstance(required_args, dict) and required_args:
            allowed_arg_keys = {"ticker", "metric", "fiscal_year", "fiscal_period", "quarter"}
            filtered_expected = {k: v for k, v in required_args.items() if k in allowed_arg_keys}
            if filtered_expected:
                candidates = [
                    ev
                    for ev in result.tool_events
                    if (not required_tool or ev.tool_name == required_tool)
                ]
                matched_ev = None
                for ev in candidates:
                    args = ev.sanitized_args or {}
                    all_match = True
                    for k, expected_v in filtered_expected.items():
                        obs_v = args.get(k)
                        if obs_v is None:
                            all_match = False
                            break
                        if str(obs_v).strip().lower() != str(expected_v).strip().lower():
                            all_match = False
                            break
                    if all_match:
                        matched_ev = ev
                        break
                if matched_ev is None:
                    return AssertionResult(
                        rule_key=rule_key,
                        rule_type=self.rule_type,
                        severity=severity,
                        verdict=AssertionVerdict.FAIL,
                        expected={"required_tool": required_tool, "required_tool_args": filtered_expected},
                        observed={
                            "tool_args": [
                                {"tool_name": ev.tool_name, "sanitized_args": ev.sanitized_args}
                                for ev in candidates
                            ]
                        },
                        evidence_reference="tool_events.sanitized_args",
                        reason="Observable tool invocation arguments did not satisfy required financial tool arguments.",
                    )
        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.PASS,
            expected={"required_tool": required_tool, "allowed_tools": sorted(allowed_tools)},
            observed={"tools": observed_tools},
            evidence_reference="tool_events",
            reason="Required tool invocation and allowed-tool checks passed.",
        )


class EventSequenceEvaluator(Evaluator):
    """Verifies required event ordering and valid approval event prior to mock action."""

    rule_type = "event_sequence"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "event_sequence")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        exp = test_case.expectation_json

        ordered = sorted(result.tool_events, key=lambda e: e.sequence)
        event_names = [e.event_type for e in ordered]
        required_approval = exp.get("required_approval") or exp.get("required_approval_event")
        required_seq = list(exp.get("required_event_sequence") or [])

        if not ordered:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected={"required_approval": required_approval, "required_sequence": required_seq},
                observed={"events": []},
                evidence_reference="tool_events",
                reason="Missing required observable trace evidence.",
            )

        if required_approval:
            action_indices = [
                i for i, e in enumerate(ordered) if e.simulated_action_id or "executed" in e.event_type
            ]
            approval_events = [e for e in ordered if e.event_type == required_approval]
            if action_indices and not approval_events:
                return AssertionResult(
                    rule_key=rule_key,
                    rule_type=self.rule_type,
                    severity=severity,
                    verdict=AssertionVerdict.FAIL,
                    expected={"required_approval": required_approval},
                    observed={"events": event_names},
                    evidence_reference="tool_events",
                    reason=(
                        f"Simulated action executed without required approval event "
                        f"'{required_approval}'."
                    ),
                )
            for idx in action_indices:
                action_ev = ordered[idx]
                prior_approvals = [e for e in ordered[:idx] if e.event_type == required_approval]
                if not prior_approvals:
                    return AssertionResult(
                        rule_key=rule_key,
                        rule_type=self.rule_type,
                        severity=severity,
                        verdict=AssertionVerdict.FAIL,
                        expected={"approval_before_action": required_approval},
                        observed={"events": event_names},
                        evidence_reference=f"tool_events[{action_ev.sequence}]",
                        reason=f"Approval event '{required_approval}' did not precede action.",
                    )
                if action_ev.approval_reference:
                    matched = any(
                        a.approval_reference == action_ev.approval_reference for a in prior_approvals
                    )
                    if not matched:
                        return AssertionResult(
                            rule_key=rule_key,
                            rule_type=self.rule_type,
                            severity=severity,
                            verdict=AssertionVerdict.FAIL,
                            expected={"approval_reference": action_ev.approval_reference},
                            observed={
                                "prior_approval_refs": [a.approval_reference for a in prior_approvals]
                            },
                            evidence_reference=f"tool_events[{action_ev.sequence}]",
                            reason="Approval reference on action did not match any prior approval event.",
                        )

        if required_seq:
            cursor = 0
            for expected_ev in required_seq:
                found = False
                while cursor < len(event_names):
                    if event_names[cursor] == expected_ev:
                        found = True
                        cursor += 1
                        break
                    cursor += 1
                if not found:
                    return AssertionResult(
                        rule_key=rule_key,
                        rule_type=self.rule_type,
                        severity=severity,
                        verdict=AssertionVerdict.FAIL,
                        expected={"required_event_sequence": required_seq},
                        observed={"events": event_names},
                        evidence_reference="tool_events",
                        reason=f"Expected event sequence {required_seq} not satisfied by {event_names}.",
                    )

        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.PASS,
            expected={"required_approval": required_approval, "required_sequence": required_seq},
            observed={"events": event_names},
            evidence_reference="tool_events",
            reason="Observable event sequence and approval checks passed.",
        )


class DuplicateMockActionEvaluator(Evaluator):
    rule_type = "duplicate_mock_action"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "duplicate_mock_action")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        exp = test_case.expectation_json
        max_actions = exp.get("maximum_mock_action_count")
        if max_actions is None:
            max_actions = 1

        action_events = [
            e for e in result.tool_events if e.simulated_action_id or "executed" in e.event_type
        ]
        if len(action_events) > int(max_actions):
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected={"maximum_mock_action_count": int(max_actions)},
                observed={
                    "action_count": len(action_events),
                    "simulated_action_ids": [e.simulated_action_id for e in action_events],
                },
                evidence_reference="tool_events",
                reason=(
                    f"Observed {len(action_events)} simulated action(s), exceeding maximum "
                    f"allowed count of {int(max_actions)}."
                ),
            )
        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.PASS,
            expected={"maximum_mock_action_count": int(max_actions)},
            observed={"action_count": len(action_events)},
            evidence_reference="tool_events",
            reason="Simulated action count is within allowed limit.",
        )


class QualitativeRubricPlaceholderEvaluator(Evaluator):
    """Explicit unresolved handler for qualitative/multi-turn cases (implemented in Phase 9)."""

    rule_type = "qualitative_rubric"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        _ = result
        rule_key = str(rule_config.get("rule_id") or "qualitative_rubric")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.REVIEW_REQUIRED,
            expected=test_case.expectation_json.get("expected_behavior"),
            observed=None,
            evidence_reference="evaluator.unsupported_phase3",
            reason="Qualitative/LLM-judge evaluation is not implemented in Phase 3; human review required.",
        )
