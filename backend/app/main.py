"""FastAPI application factory with lifespan, CORS, request tracking, and safe errors."""

import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine

from app.api.advanced_eval import router as advanced_eval_router
from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.datasets import router as datasets_router
from app.api.evaluators import router as evaluators_router
from app.api.governance import router as governance_router
from app.api.health import router as health_router
from app.api.mutations import router as mutations_router
from app.api.projects import router as projects_router
from app.api.runs import router as runs_router
from app.api.targets import router as targets_router
from app.core.config import Settings, get_settings
from app.core.context import request_id_var
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.security import LoginRateLimiter
from app.database.session import create_db_engine, create_session_factory

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    """Create and configure the EvalGuard AI FastAPI application."""
    cfg = settings or get_settings()
    configure_logging("INFO" if cfg.APP_ENV != "test" else "WARNING")

    owns_engine = engine is None
    db_engine = engine or create_db_engine(cfg)
    session_factory = create_session_factory(db_engine)
    rate_limiter = LoginRateLimiter(
        max_attempts=cfg.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
        window_seconds=cfg.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting EvalGuard AI backend",
            extra={"extra_fields": {"environment": cfg.APP_ENV}},
        )
        yield
        if owns_engine:
            db_engine.dispose()
            logger.info("Disposed database engine pool")

    app = FastAPI(
        title=cfg.APP_NAME,
        version="0.1.0",
        description=(
            "AI Reliability Engineering, Agent Evaluation, and Release Governance "
            "Platform (Phase 1)"
        ),
        openapi_url="/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.engine = db_engine
    app.state.session_factory = session_factory
    app.state.login_rate_limiter = rate_limiter

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
    )

    @app.middleware("http")
    async def request_context_middleware(request: Request, call_next) -> Response:
        req_id = request.headers.get("x-request-id") or str(uuid4())
        req_id = req_id[:64]
        token = request_id_var.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = req_id
            response.headers["X-Process-Time-Ms"] = str(duration_ms)
            logger.info(
                "HTTP request completed",
                extra={
                    "extra_fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "duration_ms": duration_ms,
                    }
                },
            )
            return response
        finally:
            request_id_var.reset(token)

    register_exception_handlers(app)

    app.include_router(health_router)

    api_v1 = APIRouter(prefix=cfg.API_V1_PREFIX)
    api_v1.include_router(advanced_eval_router)
    api_v1.include_router(analytics_router)
    api_v1.include_router(auth_router)
    api_v1.include_router(projects_router)
    api_v1.include_router(targets_router)
    api_v1.include_router(datasets_router)
    api_v1.include_router(evaluators_router)
    api_v1.include_router(governance_router)
    api_v1.include_router(mutations_router)
    api_v1.include_router(runs_router)
    app.include_router(api_v1)

    return app


app = create_app()
