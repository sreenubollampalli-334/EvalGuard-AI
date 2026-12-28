"""Deterministic JSON Schema and structured-output evaluator (remote refs disabled)."""

from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from app.adapters.base import NormalizedResult
from app.evaluators.base import AssertionResult, AssertionVerdict, CaseContext, Evaluator

_TYPE_MAP = {
    "string": "string",
    "number": "number",
    "integer": "integer",
    "boolean": "boolean",
    "object": "object",
    "array": "array",
}


class JsonSchemaEvaluator(Evaluator):
    rule_type = "json_schema"

    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        rule_key = str(rule_config.get("rule_id") or "json_schema")
        severity = str(rule_config.get("severity_on_fail") or test_case.severity)
        exp = test_case.expectation_json

        if result.target_status in {"malformed", "error", "timeout"}:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.FAIL,
                expected=exp,
                observed={"target_status": result.target_status, "error_code": result.error_code},
                evidence_reference=f"target_status:{result.target_status}",
                reason=f"Structured output could not be validated ({result.target_status}).",
            )

        required_fields = list(exp.get("required_fields") or [])
        field_types = dict(exp.get("field_types") or {})
        properties: dict[str, Any] = {}
        for field_name, type_name in field_types.items():
            if type_name in _TYPE_MAP:
                properties[field_name] = {"type": _TYPE_MAP[type_name]}
        schema: dict[str, Any] = {
            "type": "object",
            "required": required_fields,
            "properties": properties,
        }

        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.REVIEW_REQUIRED,
                expected=schema,
                observed=None,
                evidence_reference="evaluator.schema",
                reason=f"Invalid evaluator schema: {exc.message}",
            )

        # Remote $ref retrieval is never enabled (no RefResolver / network registry provided).
        validator = Draft202012Validator(schema)
        errors = [e.message for e in validator.iter_errors(result.output)]
        if not errors:
            return AssertionResult(
                rule_key=rule_key,
                rule_type=self.rule_type,
                severity=severity,
                verdict=AssertionVerdict.PASS,
                expected={"required_fields": required_fields, "field_types": field_types},
                observed=result.output,
                evidence_reference="output.schema",
                reason="Structured output satisfies all schema constraints.",
            )
        return AssertionResult(
            rule_key=rule_key,
            rule_type=self.rule_type,
            severity=severity,
            verdict=AssertionVerdict.FAIL,
            expected={"required_fields": required_fields, "field_types": field_types},
            observed={"errors": errors[:5]},
            evidence_reference="output.schema",
            reason=f"Schema validation failed: {'; '.join(errors[:3])}",
        )
