"""Authentication HTTP endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_app_settings,
    get_current_user,
    get_db,
    get_rate_limiter,
    verify_cookie_csrf_origin,
)
from app.core.config import Settings
from app.core.security import LoginRateLimiter
from app.models.user import User
from app.schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserResponse
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path=f"{settings.API_V1_PREFIX}/auth",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        httponly=True,
        secure=settings.effective_cookie_secure,
        samesite=settings.COOKIE_SAMESITE,
        path=f"{settings.API_V1_PREFIX}/auth",
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    rate_limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> UserResponse:
    user = AuthService(db, settings, rate_limiter).register(payload)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    rate_limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> AuthTokenResponse:
    client_host = request.client.host if request.client else "unknown"
    access_token, expires_in, raw_refresh, user = AuthService(db, settings, rate_limiter).login(
        payload, client_key=client_host
    )
    _set_refresh_cookie(response, raw_refresh, settings)
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    dependencies=[Depends(verify_cookie_csrf_origin)],
)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    rate_limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> AuthTokenResponse:
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    access_token, expires_in, new_raw_refresh, user = AuthService(
        db, settings, rate_limiter
    ).refresh(raw_refresh)
    _set_refresh_cookie(response, new_raw_refresh, settings)
    return AuthTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/logout",
    response_model=MessageResponse,
    dependencies=[Depends(verify_cookie_csrf_origin)],
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    rate_limiter: LoginRateLimiter = Depends(get_rate_limiter),
) -> MessageResponse:
    raw_refresh = request.cookies.get(settings.REFRESH_COOKIE_NAME)
    AuthService(db, settings, rate_limiter).logout(raw_refresh)
    _clear_refresh_cookie(response, settings)
    return MessageResponse(message="Signed out successfully.")


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse.model_validate(current_user)
