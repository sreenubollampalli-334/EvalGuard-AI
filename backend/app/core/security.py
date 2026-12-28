"""Password hashing (Argon2id), JWT access tokens, refresh token helpers, and rate limiter."""

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import Settings
from app.core.errors import UnauthorizedError

# Single password hashing implementation: Argon2id
_password_hasher = PasswordHasher(type=Type.ID)

ACCESS_TOKEN_TYPE = "access"
TOKEN_ISSUER = "evalguard-ai"


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_password_rehash(password_hash: str) -> bool:
    """Check whether a stored Argon2id hash should be upgraded."""
    return _password_hasher.check_needs_rehash(password_hash)


def generate_refresh_token() -> str:
    """Generate a high-entropy URL-safe opaque refresh credential."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an opaque refresh token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: str,
    email: str,
    settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a short-lived signed JWT access token.

    Returns (encoded_token, expires_in_seconds).
    """
    now = datetime.now(UTC)
    delta = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    exp = now + delta
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "typ": ACCESS_TOKEN_TYPE,
        "iss": TOKEN_ISSUER,
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return token, max(1, int(delta.total_seconds()))


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Validate and decode a signed JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=TOKEN_ISSUER,
            options={"require": ["sub", "typ", "exp", "iat", "jti", "iss"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired.", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Invalid access token.", code="invalid_token") from exc

    if payload.get("typ") != ACCESS_TOKEN_TYPE:
        raise UnauthorizedError("Invalid token type.", code="invalid_token_type")
    if not isinstance(payload.get("sub"), str) or not payload["sub"]:
        raise UnauthorizedError("Invalid token subject.", code="invalid_token")
    return payload


class LoginRateLimiter:
    """Bounded in-memory sliding-window rate limiter for local single-instance deployments.

    LIMITATION: State is stored per process in memory and resets on restart. It is not shared
    across multiple workers/instances and should be replaced or supplemented with a reverse
    proxy or distributed store in multi-instance production deployments.
    """

    def __init__(
        self, *, max_attempts: int = 10, window_seconds: int = 60, max_keys: int = 10000
    ) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune_key(self, key: str, now: float) -> deque[float]:
        cutoff = now - self.window_seconds
        bucket = self._attempts[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def check(self, key: str) -> tuple[bool, int]:
        """Check whether key is allowed. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            if len(self._attempts) > self.max_keys:
                stale_keys = [
                    k
                    for k, v in self._attempts.items()
                    if not v or v[-1] <= now - self.window_seconds
                ]
                for stale in stale_keys:
                    self._attempts.pop(stale, None)
            bucket = self._prune_key(key, now)
            if len(bucket) >= self.max_attempts:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
                return False, retry_after
            return True, 0

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._prune_key(key, now)
            bucket.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def clear_all(self) -> None:
        with self._lock:
            self._attempts.clear()
