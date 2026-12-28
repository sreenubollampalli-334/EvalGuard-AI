"""Reusable FastAPI dependencies for settings, DB sessions, authentication, and CSRF checks."""

from collections.abc import Generator
from urllib.parse import urlsplit

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security import LoginRateLimiter, decode_access_token
from app.database.session import get_db_session
from app.models.user import User
from app.repositories.user_repository import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_rate_limiter(request: Request) -> LoginRateLimiter:
    return request.app.state.login_rate_limiter


def get_db(request: Request) -> Generator[Session, None, None]:
    yield from get_db_session(request.app.state.session_factory)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Missing bearer access token.", code="missing_token")

    payload = decode_access_token(credentials.credentials, settings)
    user = UserRepository(db).get_by_id(payload["sub"])
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid or inactive account.", code="account_inactive")
    return user


def verify_cookie_csrf_origin(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Reject cross-site requests carrying refresh cookies when Origin/Referer mismatches."""
    origin = request.headers.get("origin")
    if origin:
        if origin not in settings.cors_origins_list:
            raise ForbiddenError("Cross-origin request rejected.", code="csrf_origin_rejected")
        return
    referer = request.headers.get("referer")
    if referer:
        parsed = urlsplit(referer)
        referer_origin = f"{parsed.scheme}://{parsed.netloc}"
        if referer_origin not in settings.cors_origins_list:
            raise ForbiddenError("Cross-origin request rejected.", code="csrf_origin_rejected")
