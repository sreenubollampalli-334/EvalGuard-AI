"""Deterministic canonical JSON serialization, SHA-256 hashing, and config safety checks."""

import hashlib
import json
import math
import re
from decimal import Decimal
from typing import Any

# Keys forbidden in target/version/evaluator config JSON to prevent storing credentials or destinations.
FORBIDDEN_CONFIG_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "password",
        "passwd",
        "secret",
        "client_secret",
        "jwt_secret",
        "token",
        "access_token",
        "refresh_token",
        "bearer",
        "authorization",
        "private_key",
        "credentials",
        "credential",
        "webhook",
        "webhook_url",
        "endpoint",
        "endpoint_url",
        "base_url",
        "url",
        "callback_url",
        "dsn",
        "connection_string",
        "command",
        "cmd",
        "shell",
        "script",
        "code",
        "exec",
        "eval",
    }
)

_URL_VALUE_PATTERN = re.compile(r"^\s*https?://", re.IGNORECASE)


def _normalize_value(value: Any) -> Any:
    """Recursively normalize values for canonical JSON hashing.

    Rejects non-finite floats (NaN, Infinity, -Infinity).
    Converts Decimal values to normalized exact string representations.
    """
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite Decimal values are not allowed.")
        return format(value.normalize(), "f")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Non-finite float values (NaN/Infinity) are not allowed.")
        return value
    if isinstance(value, int | str):
        return value
    if isinstance(value, list):
        return [_normalize_value(item) for item in value]
    if isinstance(value, dict):
        return {
            str(k): _normalize_value(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))
        }
    raise ValueError(f"Unsupported value type for canonical serialization: {type(value).__name__}")


def canonical_json_dumps(value: Any) -> str:
    """Serialize value to deterministic canonical JSON (sorted keys, compact separators)."""
    normalized = _normalize_value(value)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_canonical(value: Any) -> str:
    """Compute SHA-256 hex digest over deterministic canonical JSON."""
    payload = canonical_json_dumps(value).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def ensure_safe_config_mapping(data: dict[str, Any], *, forbid_urls: bool = True) -> None:
    """Recursively reject credential, destination URL, or code-execution keys in config JSON."""
    for key, value in data.items():
        lower_key = str(key).strip().lower()
        if lower_key in FORBIDDEN_CONFIG_KEYS:
            raise ValueError(
                f"Configuration key '{key}' is not permitted (no credentials, URLs, or executable fields)."
            )
        if isinstance(value, dict):
            ensure_safe_config_mapping(value, forbid_urls=forbid_urls)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    ensure_safe_config_mapping(item, forbid_urls=forbid_urls)
                elif forbid_urls and isinstance(item, str) and _URL_VALUE_PATTERN.match(item):
                    raise ValueError(
                        "Arbitrary network URLs are not permitted in configuration JSON."
                    )
        elif forbid_urls and isinstance(value, str) and _URL_VALUE_PATTERN.match(value):
            raise ValueError(
                f"Configuration value for '{key}' must not contain an arbitrary network URL."
            )
