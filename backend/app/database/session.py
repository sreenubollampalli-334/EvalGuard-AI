"""SQLAlchemy engine, session factory, request-scoped sessions, and readiness checks."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings

# Expected Alembic migration head revision for Phase 10 hardening
EXPECTED_SCHEMA_REVISION = "0009_phase10_hardening"


def create_db_engine(settings: Settings) -> Engine:
    """Create a pooled SQLAlchemy 2.x engine configured for MySQL 8 (utf8mb4, UTC)."""
    return create_engine(
        settings.sqlalchemy_database_url,
        pool_pre_ping=True,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_recycle=settings.DB_POOL_RECYCLE_SECONDS,
        future=True,
        connect_args={"init_command": "SET time_zone = '+00:00'"},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a SQLAlchemy session factory."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def check_database_readiness(
    engine: Engine,
    *,
    expected_revision: str | None = EXPECTED_SCHEMA_REVISION,
) -> dict[str, Any]:
    """Verify authenticated database connectivity and expected Alembic migration state.

    Never returns credentials, hosts, ports, or connection URLs.
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            revision: str | None = None
            has_alembic_table = (
                conn.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.tables "
                        "WHERE table_schema = DATABASE() AND table_name = 'alembic_version'"
                    )
                ).scalar_one()
                > 0
            )
            if has_alembic_table:
                revision = conn.execute(
                    text("SELECT version_num FROM alembic_version LIMIT 1")
                ).scalar_one_or_none()
    except SQLAlchemyError:
        return {"database": "unavailable", "migrations": "unknown", "ready": False}

    if expected_revision is not None and revision != expected_revision:
        return {"database": "ok", "migrations": "out_of_date", "ready": False}
    return {"database": "ok", "migrations": "ok", "ready": True}


def get_db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Yield a request-scoped database session with safe rollback and cleanup."""
    db = session_factory()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
