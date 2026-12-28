"""Target and TargetVersion Pydantic schemas with server-controlled adapter whitelists."""

import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.canonical import ensure_safe_config_mapping
from app.models.target import TargetType

# Explicit server-controlled adapter keys per target type.
ALLOWED_ADAPTER_KEYS: dict[TargetType, frozenset[str]] = {
    TargetType.FIXTURE: frozenset({"fixture_static_v1"}),
    TargetType.MODEL_API: frozenset({"model_api_placeholder_v1"}),
    TargetType.FINSIGHT: frozenset(
        {"finsight_readonly_v1", "finsight_replay_v1", "finsight_live_local_v1"}
    ),
    TargetType.MOCK_AGENT: frozenset({"mock_refund_agent_v1"}),
}

# Accurate execution availability status reported to API & UI consumers.
TARGET_EXECUTION_STATUS: dict[TargetType, str] = {
    TargetType.FIXTURE: "registration_only_phase3_planned",
    TargetType.MODEL_API: "metadata_only_not_implemented",
    TargetType.FINSIGHT: "replay_and_gated_live_local_phase6",
    TargetType.MOCK_AGENT: "sandbox_enabled_phase7",
}

_VERSION_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_HASH_RE = re.compile(r"^[a-fA-F0-9]{7,64}$")


class TargetCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    target_type: TargetType
    adapter_key: str = Field(..., min_length=2, max_length=64)
    allowed_config_json: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Target name must be at least 2 characters long.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("allowed_config_json")
    @classmethod
    def check_safe_config(cls, value: dict[str, Any]) -> dict[str, Any]:
        ensure_safe_config_mapping(value, forbid_urls=True)
        return value

    @model_validator(mode="after")
    def validate_adapter_key(self) -> "TargetCreateRequest":
        allowed = ALLOWED_ADAPTER_KEYS[self.target_type]
        if self.adapter_key not in allowed:
            raise ValueError(
                f"Adapter key '{self.adapter_key}' is not permitted for target type "
                f"'{self.target_type.value}'. Allowed: {sorted(allowed)}."
            )
        return self


class TargetUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    allowed_config_json: dict[str, Any] | None = None
    enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Target name must be at least 2 characters long.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("allowed_config_json")
    @classmethod
    def check_safe_config(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is not None:
            ensure_safe_config_mapping(value, forbid_urls=True)
        return value


class TargetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    name: str
    description: str | None
    target_type: TargetType
    adapter_key: str
    allowed_config_json: dict[str, Any]
    enabled: bool
    execution_status: str
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TargetVersionCreateRequest(BaseModel):
    version_label: str = Field(..., min_length=1, max_length=100)
    source_commit: str | None = Field(default=None, max_length=64)
    model_id: str | None = Field(default=None, max_length=120)
    prompt_hash: str | None = Field(default=None, max_length=64)
    config_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("version_label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        cleaned = value.strip()
        if not _VERSION_LABEL_RE.match(cleaned):
            raise ValueError(
                "Version label must start with alphanumeric and contain only letters, "
                "numbers, dots, underscores, or hyphens."
            )
        return cleaned

    @field_validator("source_commit", "prompt_hash")
    @classmethod
    def validate_hex_ref(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        if not _HASH_RE.match(cleaned):
            raise ValueError("Value must be a valid 7–64 character hexadecimal identifier.")
        return cleaned.lower()

    @field_validator("config_json")
    @classmethod
    def check_safe_config(cls, value: dict[str, Any]) -> dict[str, Any]:
        ensure_safe_config_mapping(value, forbid_urls=True)
        return value


class TargetVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    target_id: str
    version_label: str
    source_commit: str | None
    model_id: str | None
    prompt_hash: str | None
    config_json: dict[str, Any]
    config_hash: str
    created_by: str | None
    created_at: datetime
