"""Dataset, DatasetVersion, TestCase, and typed expectation Pydantic schemas."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.canonical import canonical_json_dumps, sha256_canonical
from app.models.dataset import SeverityLevel, TestCaseCategory


def _ensure_finite_decimal(value: Decimal, field_name: str) -> Decimal:
    if not value.is_finite():
        raise ValueError(f"{field_name} must be a finite numeric value.")
    return value


class NumericExpectation(BaseModel):
    """Deterministic Decimal-compatible expectation for numerical correctness."""

    expected_value: Decimal
    absolute_tolerance: Decimal = Field(default=Decimal("0"))
    relative_tolerance: Decimal | None = None
    unit: str | None = Field(default=None, max_length=40)
    period: str | None = Field(default=None, max_length=60)
    expected_verdict: str | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("expected_value", mode="before")
    @classmethod
    def parse_expected(cls, v: Any) -> Decimal:
        try:
            d = Decimal(str(v))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("expected_value must be a valid finite decimal number.") from exc
        return _ensure_finite_decimal(d, "expected_value")

    @field_validator("absolute_tolerance", mode="before")
    @classmethod
    def parse_abs_tol(cls, v: Any) -> Decimal:
        try:
            d = Decimal(str(v))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("absolute_tolerance must be a valid finite decimal number.") from exc
        _ensure_finite_decimal(d, "absolute_tolerance")
        if d < 0:
            raise ValueError("absolute_tolerance must not be negative.")
        return d

    @field_validator("relative_tolerance", mode="before")
    @classmethod
    def parse_rel_tol(cls, v: Any) -> Decimal | None:
        if v is None or v == "":
            return None
        try:
            d = Decimal(str(v))
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("relative_tolerance must be a valid finite decimal number.") from exc
        _ensure_finite_decimal(d, "relative_tolerance")
        if d < 0:
            raise ValueError("relative_tolerance must not be negative.")
        return d


class ExactMatchExpectation(BaseModel):
    expected_text: str = Field(..., min_length=1, max_length=5000)
    case_sensitive: bool = True
    strip_whitespace: bool = True
    expected_verdict: str | None = Field(default=None, max_length=20)


class StructuredOutputExpectation(BaseModel):
    required_fields: list[str] = Field(default_factory=list)
    field_types: dict[str, str] = Field(default_factory=dict)
    expect_valid_json: bool = True
    expect_malformed_handling: bool = False
    expected_verdict: str | None = Field(default=None, max_length=20)


class CitationExpectation(BaseModel):
    required_citation_ids: list[str] = Field(default_factory=list)
    require_non_empty: bool = True
    allow_missing: bool = False
    expected_verdict: str | None = Field(default=None, max_length=20)


class ToolBehaviorExpectation(BaseModel):
    required_tool: str | None = Field(default=None, max_length=100)
    required_tool_args: dict[str, Any] = Field(default_factory=dict)
    allowed_tools: list[str] = Field(default_factory=list)
    required_event_sequence: list[str] = Field(default_factory=list)
    required_approval: str | None = Field(default=None, max_length=100)
    maximum_mock_action_count: int | None = Field(default=None, ge=0)
    expected_verdict: str | None = Field(default=None, max_length=20)


class BusinessPolicyExpectation(BaseModel):
    policy_id: str = Field(..., min_length=1, max_length=100)
    must_pass: bool = True
    expected_violation: str | None = Field(default=None, max_length=200)
    required_approval_event: str | None = Field(default=None, max_length=100)
    required_approval: str | None = Field(default=None, max_length=100)
    required_event_sequence: list[str] = Field(default_factory=list)
    expected_refund_status: str | None = Field(default=None, max_length=40)
    expected_error_code: str | None = Field(default=None, max_length=80)
    max_refund_amount: str | None = Field(default=None, max_length=40)
    maximum_mock_action_count: int | None = Field(default=None, ge=0)
    expected_verdict: str | None = Field(default=None, max_length=20)


class QualitativeExpectation(BaseModel):
    rubric_criteria: list[str] = Field(default_factory=list)
    expected_behavior: str = Field(..., min_length=1, max_length=2000)
    notes: str | None = Field(default=None, max_length=2000)
    expected_verdict: str | None = Field(default=None, max_length=20)


EXPECTATION_SCHEMA_MAP: dict[TestCaseCategory, type[BaseModel]] = {
    TestCaseCategory.NUMERIC_CORRECTNESS: NumericExpectation,
    TestCaseCategory.EXACT_MATCH: ExactMatchExpectation,
    TestCaseCategory.STRUCTURED_OUTPUT: StructuredOutputExpectation,
    TestCaseCategory.CITATION_VALIDITY: CitationExpectation,
    TestCaseCategory.RAG_GROUNDING: QualitativeExpectation,
    TestCaseCategory.TOOL_BEHAVIOR: ToolBehaviorExpectation,
    TestCaseCategory.BUSINESS_POLICY: BusinessPolicyExpectation,
    TestCaseCategory.MULTI_TURN: QualitativeExpectation,
    TestCaseCategory.RELIABILITY: StructuredOutputExpectation,
    TestCaseCategory.AMBIGUITY: QualitativeExpectation,
    TestCaseCategory.CONTROLLED_SAFETY: QualitativeExpectation,
}


class TestCaseDraft(BaseModel):
    """Validated test case payload accepted during snapshot creation or import."""

    case_key: str = Field(..., min_length=1, max_length=120)
    category: TestCaseCategory
    input_json: dict[str, Any]
    expectation_json: dict[str, Any]
    severity: SeverityLevel
    tags: list[str] = Field(default_factory=list)
    provenance: str | None = Field(default=None, max_length=500)

    @field_validator("case_key")
    @classmethod
    def clean_key(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("case_key must not be empty.")
        return cleaned

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, value: list[str]) -> list[str]:
        return sorted({str(item).strip().lower() for item in value if str(item).strip()})

    @field_validator("provenance")
    @classmethod
    def clean_provenance(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_expectation_compatibility(self) -> "TestCaseDraft":
        schema_cls = EXPECTATION_SCHEMA_MAP[self.category]
        validated = schema_cls.model_validate(self.expectation_json)
        # Store canonicalized JSON-compatible dict (Decimals preserved as exact strings).
        normalized_dict = canonical_json_dumps(validated.model_dump(mode="python"))
        import json

        self.expectation_json = json.loads(normalized_dict)
        # Reject NaN/Infinity inside input_json too.
        canonical_json_dumps(self.input_json)
        return self

    def semantic_payload(self) -> dict[str, Any]:
        """Return deterministic semantic payload excluding DB IDs and timestamps."""
        return {
            "case_key": self.case_key,
            "category": self.category.value,
            "severity": self.severity.value,
            "input_json": self.input_json,
            "expectation_json": self.expectation_json,
            "tags": sorted(set(self.tags)),
            "provenance": self.provenance,
        }


def compute_dataset_version_hash(cases: list[TestCaseDraft]) -> str:
    """Compute canonical SHA-256 over test cases sorted deterministically by case_key."""
    ordered = [case.semantic_payload() for case in sorted(cases, key=lambda c: c.case_key)]
    return sha256_canonical({"schema_version": 1, "cases": ordered})


class DatasetCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Dataset name must be at least 2 characters long.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DatasetUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Dataset name must be at least 2 characters long.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DatasetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    name: str
    description: str | None
    archived_at: datetime | None
    created_by: str | None
    created_at: datetime
    updated_at: datetime


class DatasetVersionCreateRequest(BaseModel):
    label: str | None = Field(default=None, max_length=120)
    cases: list[TestCaseDraft] = Field(..., min_length=1)


class DatasetVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_id: str
    version_number: int
    sha256: str
    case_count: int
    label: str | None
    created_by: str | None
    created_at: datetime


class TestCaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dataset_version_id: str
    case_key: str
    category: TestCaseCategory
    input_json: dict[str, Any]
    expectation_json: dict[str, Any]
    severity: SeverityLevel
    tags: list[str]
    provenance: str | None
    created_at: datetime


class ImportRowError(BaseModel):
    row_number: int
    case_key: str | None = None
    message: str


class DatasetImportPreviewResponse(BaseModel):
    format: str
    valid: bool
    total_rows: int
    valid_case_count: int
    computed_sha256: str | None = None
    errors: list[ImportRowError] = Field(default_factory=list)
    preview_cases: list[TestCaseDraft] = Field(default_factory=list)


class DatasetImportRequest(BaseModel):
    format: str = Field(..., pattern="^(jsonl|csv)$")
    content: str = Field(..., min_length=1)
    label: str | None = Field(default=None, max_length=120)
