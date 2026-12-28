"""Root, liveness, and readiness routes."""

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import JSONResponse

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.database.session import check_database_readiness

router = APIRouter(tags=["health"])


@router.get("/")
def root(settings: Settings = Depends(get_app_settings)) -> dict[str, str]:
    return {
        "name": settings.APP_NAME,
        "status": "running",
        "api_prefix": settings.API_V1_PREFIX,
        "docs_url": "/docs",
    }


@router.get("/health")
def health(settings: Settings = Depends(get_app_settings)) -> dict[str, str]:
    """Liveness check: confirms the FastAPI process is responsive."""
    return {"status": "ok", "service": settings.APP_NAME, "environment": settings.APP_ENV}


@router.get("/ready")
def ready(request: Request) -> JSONResponse:
    """Readiness check: validates MySQL connectivity and migration revision safely."""
    result = check_database_readiness(request.app.state.engine)
    if not result["ready"]:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "checks": result},
        )
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"status": "ready", "checks": result},
    )
