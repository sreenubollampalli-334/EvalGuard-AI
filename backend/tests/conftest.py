"""Shared Pytest fixtures using isolated in-memory/temp SQLite schemas for unit/API tests."""

from collections.abc import Generator
from pathlib import Path

import app.models  # noqa: F401
import pytest
from app.core.config import Settings
from app.database.base import Base
from app.main import create_app
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="EvalGuard AI Test",
        APP_ENV="test",
        APP_SECRET_KEY="test-app-secret-key-for-unit-tests-only",
        JWT_SECRET="test-jwt-secret-key-for-unit-tests-only",
        MYSQL_PASSWORD="unit-test-placeholder-not-used",
        CORS_ORIGINS="http://127.0.0.1:5173,http://localhost:5173",
        ACCESS_TOKEN_EXPIRE_MINUTES=15,
        REFRESH_TOKEN_EXPIRE_DAYS=7,
        LOGIN_RATE_LIMIT_MAX_ATTEMPTS=5,
        LOGIN_RATE_LIMIT_WINDOW_SECONDS=60,
        COOKIE_SECURE=False,
        COOKIE_SAMESITE="lax",
    )


@pytest.fixture
def sqlite_engine(tmp_path: Path) -> Generator[Engine, None, None]:
    db_file = tmp_path / "test_evalguard.sqlite"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Generator[Session, None, None]:
    factory = sessionmaker(
        bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def app(test_settings: Settings, sqlite_engine: Engine) -> FastAPI:
    return create_app(settings=test_settings, engine=sqlite_engine)


@pytest.fixture
def client(app: FastAPI) -> Generator[TestClient, None, None]:
    with TestClient(app) as c:
        yield c
