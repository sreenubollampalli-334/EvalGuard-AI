"""Isolated MySQL 8 Phase 2 migration & concurrency tests (runs ONLY on *_test DB)."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import EXPECTED_SCHEMA_REVISION, create_db_engine
from app.main import create_app
from app.models.project import Project
from app.models.project_member import ProjectMember, ProjectRole
from app.models.user import User
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

TEST_DB_NAME = os.environ.get("TEST_MYSQL_DATABASE", "").strip()

pytestmark = pytest.mark.skipif(
    not TEST_DB_NAME or TEST_DB_NAME == "evalguard" or not TEST_DB_NAME.endswith("_test"),
    reason="Set TEST_MYSQL_DATABASE=evalguard_test to run isolated MySQL Phase 2 tests.",
)


def _url() -> URL:
    base = get_settings()
    return URL.create(
        drivername="mysql+pymysql",
        username=base.MYSQL_USER,
        password=base.MYSQL_PASSWORD,
        host=base.MYSQL_HOST,
        port=base.MYSQL_PORT,
        database=TEST_DB_NAME,
        query={"charset": "utf8mb4"},
    )


def test_mysql_phase2_incremental_migration_preserves_phase1_data() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    url = _url()
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url.render_as_string(hide_password=False)}"]})()

    # Reset test DB to 0001 and seed Phase 1 rows
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "0001_phase1_initial")

    engine = create_db_engine(get_settings().model_copy(update={"MYSQL_DATABASE": TEST_DB_NAME}))
    Session = sessionmaker(bind=engine)
    try:
        with Session.begin() as s:
            u = User(
                email="survive@example.com",
                password_hash=hash_password("Password123"),
                display_name="Survivor",
            )
            s.add(u)
            s.flush()
            p = Project(owner_id=u.id, name="Survivor Project", slug="survivor-project")
            s.add(p)
            s.flush()
            s.add(ProjectMember(project_id=p.id, user_id=u.id, role=ProjectRole.OWNER))

        # Incremental upgrade 0001 -> 0002
        command.upgrade(cfg, "head")
        insp = inspect(engine)
        expected = {
            "targets",
            "target_versions",
            "datasets",
            "dataset_versions",
            "test_cases",
            "evaluator_configs",
        }
        assert expected.issubset(set(insp.get_table_names()))
        with engine.connect() as c:
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
                EXPECTED_SCHEMA_REVISION
            )
            assert (
                c.execute(
                    text("SELECT COUNT(*) FROM users WHERE email='survive@example.com'")
                ).scalar_one()
                == 1
            )
            assert (
                c.execute(
                    text("SELECT COUNT(*) FROM projects WHERE slug='survivor-project'")
                ).scalar_one()
                == 1
            )

        # Downgrade 0002 -> 0001 -> upgrade head verifies reversibility
        command.downgrade(cfg, "0001_phase1_initial")
        assert "targets" not in inspect(engine).get_table_names()
        command.upgrade(cfg, "head")
        assert "targets" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_mysql_concurrent_dataset_version_allocation() -> None:
    settings = get_settings().model_copy(
        update={"MYSQL_DATABASE": TEST_DB_NAME, "APP_ENV": "test", "COOKIE_SECURE": False}
    )
    engine = create_db_engine(settings)
    app = create_app(settings=settings, engine=engine)
    try:
        with TestClient(app) as client:
            client.post(
                "/api/v1/auth/register",
                json={
                    "email": "conc@example.com",
                    "display_name": "Conc",
                    "password": "Password123",
                },
            )
            tok = client.post(
                "/api/v1/auth/login", json={"email": "conc@example.com", "password": "Password123"}
            ).json()["access_token"]
            hdr = {"Authorization": f"Bearer {tok}"}
            proj_id = client.post(
                "/api/v1/projects", json={"name": "ConcProj"}, headers=hdr
            ).json()["id"]
            ds_id = client.post(
                f"/api/v1/projects/{proj_id}/datasets", json={"name": "ConcDS"}, headers=hdr
            ).json()["id"]

            def _publish(label: str) -> tuple[int, int | None]:
                with TestClient(app) as c:
                    r = c.post(
                        f"/api/v1/datasets/{ds_id}/versions",
                        json={
                            "label": label,
                            "cases": [
                                {
                                    "case_key": "k1",
                                    "category": "EXACT_MATCH",
                                    "severity": "LOW",
                                    "input_json": {"q": label},
                                    "expectation_json": {"expected_text": "ok"},
                                }
                            ],
                        },
                        headers=hdr,
                    )
                    return r.status_code, r.json().get(
                        "version_number"
                    ) if r.status_code == 201 else None

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(_publish, ["snap-a", "snap-b"]))
            assert all(code == 201 for code, _ in results)
            assert sorted(ver for _, ver in results if ver is not None) == [1, 2]
    finally:
        engine.dispose()
