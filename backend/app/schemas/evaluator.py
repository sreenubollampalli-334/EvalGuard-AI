"""Declarative, immutable EvaluatorConfig Pydantic schemas."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.canonical import ensure_safe_config_mapping


class EvaluatorRuleType(StrEnum):
    """Whitelisted declarative evaluator rule types (no executable code allowed)."""

    EXACT_MATCH = "exact_match"
    NUMERIC_TOLERANCE = "numeric_tolerance"
    JSON_SCHEMA = "json_schema"
    CITATION_IDENTIFIERS = "citation_identifiers"
    REQUIRED_TOOL = "required_tool"
    EVENT_SEQUENCE = "event_sequence"
    DUPLICATE_MOCK_ACTION = "duplicate_mock_action"
    REFUND_BUSINESS_POLICY = "refund_business_policy"
    QUALITATIVE_RUBRIC = "qualitative_rubric"


class EvaluatorRuleDefinition(BaseModel):
    rule_id: str = Field(..., min_length=1, max_length=80)
    rule_type: EvaluatorRuleType
    severity_on_fail: str = Field(default="HIGH", pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    parameters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("parameters")
    @classmethod
    def check_safe_parameters(cls, value: dict[str, Any]) -> dict[str, Any]:
        ensure_safe_config_mapping(value, forbid_urls=True)
        return value


class EvaluatorConfigCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    rules: list[EvaluatorRuleDefinition] = Field(..., min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Evaluator config name must be at least 2 characters long.")
        return cleaned

    @field_validator("rules")
    @classmethod
    def check_unique_rule_ids(
        cls, rules: list[EvaluatorRuleDefinition]
    ) -> list[EvaluatorRuleDefinition]:
        seen: set[str] = set()
        for rule in rules:
            if rule.rule_id in seen:
                raise ValueError(f"Duplicate rule_id '{rule.rule_id}' in evaluator config.")
            seen.add(rule.rule_id)
        return rules


class EvaluatorConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    name: str
    version_number: int
    config_json: dict[str, Any]
    sha256: str
    created_by: str | None
    created_at: datetime
