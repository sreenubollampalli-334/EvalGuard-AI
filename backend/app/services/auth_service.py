"""Authentication service: registration, login, refresh rotation, replay detection, logout."""

from datetime import timedelta
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ConflictError, RateLimitError, UnauthorizedError
from app.core.security import (
    LoginRateLimiter,
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    needs_password_rehash,
    verify_password,
)
from app.database.base import ensure_utc, utc_now
from app.models.user import User
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services.audit_service import AuditService

# Precomputed dummy Argon2id hash to equalize login timing when a user does not exist.
_DUMMY_PASSWORD_HASH = hash_password("evalguard-timing-equalizer-not-a-real-password")


class AuthService:
    def __init__(
        self,
        db: Session,
        settings: Settings,
        rate_limiter: LoginRateLimiter,
    ) -> None:
        self.db = db
        self.settings = settings
        self.rate_limiter = rate_limiter
        self.users = UserRepository(db)
        self.tokens = RefreshTokenRepository(db)
        self.audit = AuditService(db)

    def _issue_token_pair(
        self,
        *,
        user: User,
        family_id: str | None = None,
    ) -> tuple[str, int, str, str]:
        """Issue an access token and persist a new hashed refresh token.

        Returns (access_token, expires_in, raw_refresh_token, refresh_token_record_id).
        """
        access_token, expires_in = create_access_token(
            user_id=user.id,
            email=user.email,
            settings=self.settings,
        )
        raw_refresh = generate_refresh_token()
        token_hash = hash_refresh_token(raw_refresh)
        expires_at = utc_now() + timedelta(days=self.settings.REFRESH_TOKEN_EXPIRE_DAYS)
        record = self.tokens.create(
            user_id=user.id,
            token_hash=token_hash,
            token_family_id=family_id or str(uuid4()),
            expires_at=expires_at,
        )
        return access_token, expires_in, raw_refresh, record.id

    def register(self, payload: RegisterRequest) -> User:
        existing = self.users.get_by_email(payload.email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.", code="email_exists")

        password_hash = hash_password(payload.password)
        try:
            user = self.users.create(
                email=payload.email,
                password_hash=password_hash,
                display_name=payload.display_name,
            )
            self.audit.record(
                action="auth.user_registered",
                resource_type="user",
                resource_id=user.id,
                actor_id=user.id,
                metadata={"email": user.email},
            )
            self.db.commit()
            self.db.refresh(user)
            return user
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "An account with this email already exists.", code="email_exists"
            ) from exc

    def login(self, payload: LoginRequest, *, client_key: str) -> tuple[str, int, str, User]:
        rate_key = f"{client_key}:{payload.email}"
        allowed, retry_after = self.rate_limiter.check(rate_key)
        if not allowed:
            raise RateLimitError(retry_after=retry_after)

        user = self.users.get_by_email(payload.email)
        if user is None:
            verify_password(payload.password, _DUMMY_PASSWORD_HASH)
            self.rate_limiter.record_failure(rate_key)
            raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")

        if not verify_password(payload.password, user.password_hash):
            self.rate_limiter.record_failure(rate_key)
            raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")

        if not user.is_active:
            self.rate_limiter.record_failure(rate_key)
            raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")

        self.rate_limiter.reset(rate_key)

        if needs_password_rehash(user.password_hash):
            user.password_hash = hash_password(payload.password)

        access_token, expires_in, raw_refresh, _ = self._issue_token_pair(user=user)
        self.audit.record(
            action="auth.login_succeeded",
            resource_type="user",
            resource_id=user.id,
            actor_id=user.id,
        )
        self.db.commit()
        return access_token, expires_in, raw_refresh, user

    def refresh(self, raw_refresh_token: str | None) -> tuple[str, int, str, User]:
        if not raw_refresh_token:
            raise UnauthorizedError("Refresh token is required.", code="missing_refresh_token")

        now = utc_now()
        token_hash = hash_refresh_token(raw_refresh_token)
        record = self.tokens.get_by_hash_for_update(token_hash)
        if record is None:
            raise UnauthorizedError("Invalid refresh token.", code="invalid_refresh_token")

        if record.revoked_at is not None:
            # Replay detected: revoke the entire token family immediately.
            revoked_count = self.tokens.revoke_family(record.token_family_id, revoked_at=now)
            self.audit.record(
                action="auth.refresh_token_replay_detected",
                resource_type="refresh_token",
                resource_id=record.id,
                actor_id=record.user_id,
                metadata={
                    "token_family_id": record.token_family_id,
                    "revoked_count": revoked_count,
                },
            )
            self.db.commit()
            raise UnauthorizedError("Refresh token has been revoked.", code="refresh_token_reused")

        expires_at = ensure_utc(record.expires_at)
        if expires_at is None or expires_at <= now:
            self.tokens.revoke_token(record, revoked_at=now)
            self.db.commit()
            raise UnauthorizedError("Refresh token has expired.", code="refresh_token_expired")

        user = self.users.get_by_id(record.user_id)
        if user is None or not user.is_active:
            self.tokens.revoke_family(record.token_family_id, revoked_at=now)
            self.db.commit()
            raise UnauthorizedError("Account is inactive or unavailable.", code="account_inactive")

        access_token, expires_in, new_raw_refresh, new_record_id = self._issue_token_pair(
            user=user,
            family_id=record.token_family_id,
        )
        self.tokens.revoke_token(
            record,
            revoked_at=now,
            replaced_by_token_id=new_record_id,
        )
        self.audit.record(
            action="auth.token_refreshed",
            resource_type="refresh_token",
            resource_id=new_record_id,
            actor_id=user.id,
            metadata={"token_family_id": record.token_family_id},
        )
        self.db.commit()
        return access_token, expires_in, new_raw_refresh, user

    def logout(self, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token:
            return
        token_hash = hash_refresh_token(raw_refresh_token)
        record = self.tokens.get_by_hash_for_update(token_hash)
        if record is None:
            return
        now = utc_now()
        if record.revoked_at is None:
            self.tokens.revoke_token(record, revoked_at=now)
            self.audit.record(
                action="auth.logout",
                resource_type="user",
                resource_id=record.user_id,
                actor_id=record.user_id,
                metadata={"token_family_id": record.token_family_id},
            )
            self.db.commit()
