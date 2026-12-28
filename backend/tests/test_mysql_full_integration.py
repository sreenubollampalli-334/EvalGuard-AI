"""Isolated full MySQL 8 integration & migration tests.

These tests ONLY run when TEST_MYSQL_DATABASE is explicitly set (for example,
TEST_MYSQL_DATABASE=evalguard_test) so destructive operations (migration downgrade,
table truncation, concurrent writes) can never touch the primary `evalguard` database.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.core.security import hash_refresh_token
from app.database.session import EXPECTED_SCHEMA_REVISION, create_db_engine
from app.main import create_app
from app.models.audit_event import AuditEvent
from app.models.project import Project
from app.models.project_member import ProjectMember, ProjectRole
from app.models.refresh_token import RefreshToken
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

TEST_DB_NAME = os.environ.get("TEST_MYSQL_DATABASE", "").strip()

pytestmark = pytest.mark.skipif(
    not TEST_DB_NAME or TEST_DB_NAME == "evalguard" or not TEST_DB_NAME.endswith("_test"),
    reason=(
        "Isolated MySQL test database not configured. Set TEST_MYSQL_DATABASE=evalguard_test "
        "(must end with '_test' and differ from 'evalguard') to run destructive MySQL "
        "integration & migration tests."
    ),
)


def _test_mysql_url() -> URL:
    base = get_settings()
    return URL.create(
        drivername="mysql+pymysql",
        username=os.environ.get("TEST_MYSQL_USER", base.MYSQL_USER),
        password=os.environ.get("TEST_MYSQL_PASSWORD", base.MYSQL_PASSWORD),
        host=os.environ.get("TEST_MYSQL_HOST", base.MYSQL_HOST),
        port=int(os.environ.get("TEST_MYSQL_PORT", str(base.MYSQL_PORT))),
        database=TEST_DB_NAME,
        query={"charset": "utf8mb4"},
    )


def test_mysql_migration_upgrade_downgrade_upgrade_and_constraints() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    url = _test_mysql_url()
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url.render_as_string(hide_password=False)}"]})()

    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    settings = get_settings().model_copy(update={"MYSQL_DATABASE": TEST_DB_NAME})
    engine = create_db_engine(settings)
    try:
        insp = inspect(engine)
        assert {
            "users",
            "refresh_tokens",
            "projects",
            "project_members",
            "audit_events",
            "alembic_version",
        }.issubset(set(insp.get_table_names()))
        with engine.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).scalar_one()
            assert rev == EXPECTED_SCHEMA_REVISION
    finally:
        engine.dispose()


def test_mysql_full_auth_concurrent_refresh_rbac_and_audit() -> None:
    settings = get_settings().model_copy(
        update={
            "MYSQL_DATABASE": TEST_DB_NAME,
            "APP_ENV": "test",
            "COOKIE_SECURE": False,
        }
    )
    engine = create_db_engine(settings)
    app = create_app(settings=settings, engine=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    try:
        with TestClient(app) as client:
            # 1. Register & verify Argon2id hash persisted
            r_reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": "mysql.owner@example.com",
                    "display_name": "MySQL Owner",
                    "password": "Password123",
                },
            )
            assert r_reg.status_code == 201
            owner_id = r_reg.json()["id"]

            r_login = client.post(
                "/api/v1/auth/login",
                json={"email": "mysql.owner@example.com", "password": "Password123"},
            )
            assert r_login.status_code == 200
            owner_hdr = {"Authorization": f"Bearer {r_login.json()['access_token']}"}
            cookie_name = settings.REFRESH_COOKIE_NAME
            raw_refresh = r_login.cookies[cookie_name]

            with factory() as s:
                user = s.get(User, owner_id)
                assert user is not None and user.password_hash.startswith("$argon2id$")

            # 2. Concurrent refresh with SELECT ... FOR UPDATE semantics
            def _do_refresh() -> int:
                with TestClient(app) as c:
                    return c.post(
                        "/api/v1/auth/refresh", cookies={cookie_name: raw_refresh}
                    ).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                statuses = sorted(pool.map(lambda _: _do_refresh(), range(2)))
            assert statuses == [200, 401]

            # Confirm entire family is revoked after concurrent reuse detection
            with factory() as s:
                tok = s.execute(
                    select(RefreshToken).where(
                        RefreshToken.token_hash == hash_refresh_token(raw_refresh)
                    )
                ).scalar_one()
                fam = (
                    s.execute(
                        select(RefreshToken).where(
                            RefreshToken.token_family_id == tok.token_family_id
                        )
                    )
                    .scalars()
                    .all()
                )
                assert all(t.revoked_at is not None for t in fam)

            # 3. Project creation, uniqueness, rollback, archival, and audit persistence
            proj_resp = client.post(
                "/api/v1/projects",
                json={"name": "MySQL Test Project"},
                headers=owner_hdr,
            )
            assert proj_resp.status_code == 201
            proj_id = proj_resp.json()["id"]

            with factory() as s:
                s.add(
                    ProjectMember(
                        project_id=proj_id,
                        user_id=owner_id,
                        role=ProjectRole.DEVELOPER,
                    )
                )
                with pytest.raises(IntegrityError):
                    s.commit()
                s.rollback()
                assert s.get(Project, proj_id) is not None

            assert (
                client.post(f"/api/v1/projects/{proj_id}/archive", headers=owner_hdr).status_code
                == 200
            )
            with factory() as s:
                actions = {e.action for e in s.execute(select(AuditEvent)).scalars().all()}
                assert "auth.user_registered" in actions
                assert "auth.refresh_token_replay_detected" in actions
                assert "project.created" in actions
                assert "project.archived" in actions
    finally:
        engine.dispose()
