"""Live MySQL 8 integration checks (non-destructive: read-only inspection and rolled-back tx)."""

from app.core.config import get_settings
from app.database.session import EXPECTED_SCHEMA_REVISION, create_db_engine
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text


def test_mysql_readiness_and_schema_integrity() -> None:
    settings = get_settings()
    engine = create_db_engine(settings)
    try:
        app = create_app(settings=settings, engine=engine)
        with TestClient(app) as client:
            resp = client.get("/ready")
            assert resp.status_code == 200
            body = resp.json()
            assert body["status"] == "ready"
            assert body["checks"]["database"] == "ok"
            assert body["checks"]["migrations"] == "ok"

        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        expected_tables = {
            "users",
            "refresh_tokens",
            "projects",
            "project_members",
            "audit_events",
            "alembic_version",
        }
        assert expected_tables.issubset(tables)

        # Verify Alembic revision matches head
        with engine.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar_one()
            assert rev == EXPECTED_SCHEMA_REVISION

        # Verify key foreign keys and unique constraints exist
        project_uniques = {
            tuple(sorted(c["column_names"])) for c in inspector.get_unique_constraints("projects")
        }
        assert ("owner_id", "slug") in project_uniques

        member_uniques = {
            tuple(sorted(c["column_names"]))
            for c in inspector.get_unique_constraints("project_members")
        }
        assert ("project_id", "user_id") in member_uniques

        member_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("project_members")}
        assert {"projects", "users"}.issubset(member_fks)

        token_fks = {fk["referred_table"] for fk in inspector.get_foreign_keys("refresh_tokens")}
        assert {"users", "refresh_tokens"}.issubset(token_fks)
    finally:
        engine.dispose()
