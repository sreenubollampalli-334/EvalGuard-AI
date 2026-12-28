"""Server-controlled evaluator registry and result aggregation logic."""

from typing import Any

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionResult, AssertionVerdict, CaseContext, Evaluator
from app.evaluators.business_policy import RefundBusinessPolicyEvaluator
from app.evaluators.citation_check import CitationIdentifierEvaluator
from app.evaluators.exact_match import ExactMatchEvaluator
from app.evaluators.json_schema import JsonSchemaEvaluator
from app.evaluators.numeric_tolerance import NumericToleranceEvaluator
from app.evaluators.tool_policy import (
    DuplicateMockActionEvaluator,
    EventSequenceEvaluator,
    QualitativeRubricPlaceholderEvaluator,
    RequiredToolEvaluator,
)

EVALUATOR_REGISTRY: dict[str, Evaluator] = {
    "exact_match": ExactMatchEvaluator(),
    "numeric_tolerance": NumericToleranceEvaluator(),
    "json_schema": JsonSchemaEvaluator(),
    "citation_identifiers": CitationIdentifierEvaluator(),
    "required_tool": RequiredToolEvaluator(),
    "event_sequence": EventSequenceEvaluator(),
    "duplicate_mock_action": DuplicateMockActionEvaluator(),
    "refund_business_policy": RefundBusinessPolicyEvaluator(),
    "qualitative_rubric": QualitativeRubricPlaceholderEvaluator(),
}

# Maps TestCaseCategory -> default deterministic evaluator rule types.
CATEGORY_DEFAULT_RULES: dict[str, list[str]] = {
    "NUMERIC_CORRECTNESS": ["numeric_tolerance"],
    "EXACT_MATCH": ["exact_match"],
    "STRUCTURED_OUTPUT": ["json_schema"],
    "CITATION_VALIDITY": ["citation_identifiers"],
    "TOOL_BEHAVIOR": ["required_tool", "event_sequence", "duplicate_mock_action"],
    "BUSINESS_POLICY": ["event_sequence"],
    "RELIABILITY": ["json_schema"],
    "RAG_GROUNDING": ["qualitative_rubric"],
    "MULTI_TURN": ["qualitative_rubric"],
    "AMBIGUITY": ["qualitative_rubric"],
    "CONTROLLED_SAFETY": ["qualitative_rubric"],
}


def get_evaluator(rule_type: str) -> Evaluator | None:
    return EVALUATOR_REGISTRY.get(rule_type)


def evaluate_case(
    test_case: CaseContext,
    result: NormalizedResult,
    configured_rules: list[dict[str, Any]],
) -> list[AssertionResult]:
    """Run all applicable deterministic checks for a test case.

    Unknown rule types never silently pass — they emit REVIEW_REQUIRED.
    If no rules apply for the case category, emit REVIEW_REQUIRED so a case cannot
    pass merely because zero assertions executed.
    """
    required_types = set(CATEGORY_DEFAULT_RULES.get(test_case.category, []))
    matching = [r for r in configured_rules if r.get("rule_type") in required_types]

    assertions: list[AssertionResult] = []
    if not matching and not required_types:
        assertions.append(
            AssertionResult(
                rule_key="coverage_check",
                rule_type="coverage",
                severity=test_case.severity,
                verdict=AssertionVerdict.REVIEW_REQUIRED,
                expected=test_case.category,
                observed=None,
                evidence_reference="evaluator.coverage",
                reason="No evaluator rules apply to this test case category.",
            )
        )
        return assertions

    # Execute matching rules configured in EvaluatorConfig; fall back to required defaults if omitted.
    to_run: list[dict[str, Any]] = list(matching)
    if test_case.category == "BUSINESS_POLICY":
        explicit_bp = [r for r in configured_rules if r.get("rule_type") == "refund_business_policy"]
        if explicit_bp:
            to_run = explicit_bp
        else:
            covered_types = {r.get("rule_type") for r in to_run}
            for req_type in sorted(required_types - covered_types):
                to_run.append(
                    {
                        "rule_id": f"default_{req_type}",
                        "rule_type": req_type,
                        "severity_on_fail": test_case.severity,
                        "parameters": {},
                    }
                )
    else:
        covered_types = {r.get("rule_type") for r in to_run}
        for req_type in sorted(required_types - covered_types):
            to_run.append(
                {
                    "rule_id": f"default_{req_type}",
                    "rule_type": req_type,
                    "severity_on_fail": test_case.severity,
                    "parameters": {},
                }
            )

    for rule in to_run:
        rtype = str(rule.get("rule_type") or "")
        evaluator = get_evaluator(rtype)
        if evaluator is None:
            assertions.append(
                AssertionResult(
                    rule_key=str(rule.get("rule_id") or rtype or "unknown"),
                    rule_type=rtype or "unknown",
                    severity=str(rule.get("severity_on_fail") or test_case.severity),
                    verdict=AssertionVerdict.REVIEW_REQUIRED,
                    expected=None,
                    observed=None,
                    evidence_reference="evaluator.registry",
                    reason=f"Unknown evaluator rule type '{rtype}' cannot silently pass.",
                )
            )
            continue
        assertions.append(evaluator.check(test_case, result, rule))

    return assertions


def aggregate_case_verdict(assertions: list[AssertionResult]) -> str:
    """Aggregate assertion verdicts into a case_run status string.

    Rules:
    - Empty assertion list -> REVIEW_REQUIRED (never PASS).
    - Any FAIL -> FAILED.
    - Any REVIEW_REQUIRED -> REVIEW_REQUIRED.
    - All PASS (or NOT_APPLICABLE with at least one PASS) -> PASSED.
    """
    if not assertions:
        return "REVIEW_REQUIRED"
    verdicts = {a.verdict for a in assertions}
    if AssertionVerdict.FAIL in verdicts:
        return "FAILED"
    if AssertionVerdict.REVIEW_REQUIRED in verdicts:
        return "REVIEW_REQUIRED"
    if AssertionVerdict.PASS in verdicts:
        return "PASSED"
    return "REVIEW_REQUIRED"
