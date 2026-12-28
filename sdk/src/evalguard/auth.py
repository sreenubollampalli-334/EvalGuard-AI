"""Credential resolution helpers for EvalGuard SDK/CLI automation.

Never accepts raw passwords or access tokens via CLI positional/flag arguments
when safer environment variables or interactive prompts are available.
"""

import getpass
import os

from evalguard.exceptions import EvalGuardAuthError


def get_base_url(explicit: str | None = None) -> str:
    url = (explicit or os.environ.get("EVALGUARD_BASE_URL") or "http://127.0.0.1:8000").strip()
    return url.rstrip("/")


def resolve_access_token(explicit: str | None = None) -> str | None:
    tok = explicit or os.environ.get("EVALGUARD_ACCESS_TOKEN")
    if tok and tok.strip():
        return tok.strip()
    return None


def resolve_login_credentials(*, interactive: bool = False) -> tuple[str, str]:
    email = os.environ.get("EVALGUARD_EMAIL", "").strip()
    password = os.environ.get("EVALGUARD_PASSWORD", "")
    if not email and interactive:
        email = input("EvalGuard email: ").strip()
    if not password and interactive:
        password = getpass.getpass("EvalGuard password: ")
    if not email or not password:
        raise EvalGuardAuthError(
            "Missing credentials. Set EVALGUARD_ACCESS_TOKEN, or set EVALGUARD_EMAIL and EVALGUARD_PASSWORD.",
            status_code=401,
            error_code="missing_credentials",
        )
    return email, password
