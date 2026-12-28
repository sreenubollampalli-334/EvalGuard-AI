"""Typed exceptions for the EvalGuard AI Python SDK."""

from typing import Any


class EvalGuardError(Exception):
    """Base exception for all EvalGuard SDK errors."""


class EvalGuardAPIError(EvalGuardError):
    """Structured error returned by the EvalGuard HTTP API."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        error_code: str = "api_error",
        request_id: str | None = None,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.request_id = request_id
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_code": self.error_code,
            "message": self.message,
            "status_code": self.status_code,
            "request_id": self.request_id,
        }


class EvalGuardAuthError(EvalGuardAPIError):
    """Authentication or authorization failure (HTTP 401/403 or missing credentials)."""


class EvalGuardTimeoutError(EvalGuardError):
    """Raised when an HTTP request or run polling exceeds the configured timeout."""


class EvalGuardConfigError(EvalGuardError):
    """Raised when a declarative evaluation configuration file is invalid."""
