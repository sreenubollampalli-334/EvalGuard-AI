"""Typed Evaluator contract and AssertionResult schema."""

from abc import ABC, abstractmethod
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from app.adapters.base import NormalizedResult


class AssertionVerdict(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class AssertionResult(BaseModel):
    rule_key: str = Field(..., min_length=1, max_length=100)
    rule_type: str = Field(..., min_length=1, max_length=64)
    severity: str = Field(..., pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    verdict: AssertionVerdict
    expected: Any = None
    observed: Any = None
    evidence_reference: str | None = Field(default=None, max_length=255)
    reason: str = Field(..., min_length=1, max_length=1000)


class CaseContext(BaseModel):
    case_key: str
    category: str
    severity: str
    input_json: dict[str, Any]
    expectation_json: dict[str, Any]


class Evaluator(ABC):
    """Abstract deterministic evaluator interface."""

    rule_type: str

    @abstractmethod
    def check(
        self,
        test_case: CaseContext,
        result: NormalizedResult,
        rule_config: dict[str, Any],
    ) -> AssertionResult:
        """Evaluate one assertion rule against a normalized target observation."""
