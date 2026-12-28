"""Isolated MySQL 8 Phase 3 migration, run idempotency, worker claiming, and recovery tests."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.database.base import utc_now
from app.database.session import EXPECTED_SCHEMA_REVISION, create_db_engine
from app.main import create_app
from app.models.run import CaseRun, CaseRunStatus, JobStatus, Run, RunJob, RunStatus
from app.worker import EvaluationWorker
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

TEST_DB_NAME = os.environ.get("TEST_MYSQL_DATABASE", "").strip()

pytestmark = pytest.mark.skipif(
    not TEST_DB_NAME or TEST_DB_NAME == "evalguard" or not TEST_DB_NAME.endswith("_test"),
    reason="Set TEST_MYSQL_DATABASE=evalguard_test to run isolated MySQL Phase 3 tests.",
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


def test_mysql_phase3_migration_upgrade_downgrade_upgrade() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    url = _url()
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url.render_as_string(hide_password=False)}"]})()

    command.upgrade(cfg, "head")
    engine = create_db_engine(get_settings().model_copy(update={"MYSQL_DATABASE": TEST_DB_NAME}))
    try:
        tables = set(inspect(engine).get_table_names())
        expected = {"runs", "run_jobs", "case_runs", "attempts", "assertion_results", "run_events"}
        assert expected.issubset(tables)
        with engine.connect() as c:
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
                EXPECTED_SCHEMA_REVISION
            )
        command.downgrade(cfg, "0002_phase2_targets_datasets")
        assert "runs" not in inspect(engine).get_table_names()
        command.upgrade(cfg, "head")
        assert "runs" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_mysql_run_idempotency_worker_concurrency_and_recovery() -> None:
    settings = get_settings().model_copy(
        update={"MYSQL_DATABASE": TEST_DB_NAME, "APP_ENV": "test", "COOKIE_SECURE": False}
    )
    engine = create_db_engine(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=settings, engine=engine)
    repo_root = Path(__file__).resolve().parents[2]
    jsonl = (repo_root / "evaluation" / "datasets" / "dev" / "phase3_offline_scenarios.jsonl").read_text(
        encoding="utf-8"
    )

    try:
        with TestClient(app) as client:
            client.post(
                "/api/v1/auth/register",
                json={"email": "p3.owner@example.com", "display_name": "P3", "password": "Password123"},
            )
            tok = client.post(
                "/api/v1/auth/login", json={"email": "p3.owner@example.com", "password": "Password123"}
            ).json()["access_token"]
            hdr = {"Authorization": f"Bearer {tok}"}

            proj_id = client.post("/api/v1/projects", json={"name": "P3 Proj"}, headers=hdr).json()["id"]
            tgt = client.post(
                f"/api/v1/projects/{proj_id}/targets",
                json={"name": "Fix", "target_type": "FIXTURE", "adapter_key": "fixture_static_v1"},
                headers=hdr,
            ).json()
            tv = client.post(
                f"/api/v1/targets/{tgt['id']}/versions",
                json={"version_label": "v1", "config_json": {"mode": "offline"}},
                headers=hdr,
            ).json()
            non_fix = client.post(
                f"/api/v1/projects/{proj_id}/targets",
                json={"name": "FS", "target_type": "FINSIGHT", "adapter_key": "finsight_readonly_v1"},
                headers=hdr,
            ).json()
            non_fix_tv = client.post(
                f"/api/v1/targets/{non_fix['id']}/versions",
                json={"version_label": "v1", "config_json": {}},
                headers=hdr,
            ).json()
            ds = client.post(
                f"/api/v1/projects/{proj_id}/datasets", json={"name": "P3 DS"}, headers=hdr
            ).json()
            dv = client.post(
                f"/api/v1/datasets/{ds['id']}/import",
                json={"format": "jsonl", "content": jsonl, "label": "v1"},
                headers=hdr,
            ).json()
            ec = client.post(
                f"/api/v1/projects/{proj_id}/evaluators",
                json={
                    "name": "Det",
                    "rules": [{"rule_id": "n1", "rule_type": "numeric_tolerance", "parameters": {}}],
                },
                headers=hdr,
            ).json()

            # Reject non-FIXTURE target execution
            bad = client.post(
                f"/api/v1/projects/{proj_id}/runs",
                json={
                    "target_version_id": non_fix_tv["id"],
                    "dataset_version_id": dv["id"],
                    "evaluator_config_id": ec["id"],
                },
                headers=hdr,
            )
            assert bad.status_code == 400
            assert bad.json()["error"]["code"] == "unsupported_target_type"

            # Create run + idempotency check + conflict check
            req_body = {
                "target_version_id": tv["id"],
                "dataset_version_id": dv["id"],
                "evaluator_config_id": ec["id"],
                "idempotency_key": "idem-p3-001",
            }
            r1 = client.post(f"/api/v1/projects/{proj_id}/runs", json=req_body, headers=hdr)
            assert r1.status_code == 202
            run_id = r1.json()["id"]

            r_dup = client.post(f"/api/v1/projects/{proj_id}/runs", json=req_body, headers=hdr)
            assert r_dup.status_code == 202
            assert r_dup.json()["id"] == run_id

            r_conflict = client.post(
                f"/api/v1/projects/{proj_id}/runs",
                json={**req_body, "max_cases": 5},
                headers=hdr,
            )
            assert r_conflict.status_code == 409

            # Concurrent workers: only one claims & processes the job
            w1 = EvaluationWorker(factory, worker_id="worker-1")
            w2 = EvaluationWorker(factory, worker_id="worker-2")
            with ThreadPoolExecutor(max_workers=2) as pool:
                worked = list(pool.map(lambda w: w.process_one_job(), [w1, w2]))
            assert worked.count(True) == 1

            # Verify completed run metrics
            done = client.get(f"/api/v1/runs/{run_id}", headers=hdr).json()
            assert done["status"] == "COMPLETED"
            s = done["summary"]
            assert s["total_cases"] == 22
            assert s["passed_cases"] == 8
            assert s["failed_cases"] == 13
            assert s["review_required_cases"] == 1
            assert s["critical_failed_assertions"] >= 2

            # Verify stale worker recovery marks RUNNING cases as INTERRUPTED (no silent retry)
            r_stale = client.post(
                f"/api/v1/projects/{proj_id}/runs",
                json={
                    "target_version_id": tv["id"],
                    "dataset_version_id": dv["id"],
                    "evaluator_config_id": ec["id"],
                    "max_cases": 2,
                },
                headers=hdr,
            ).json()
            with factory.begin() as db:
                run = db.get(Run, r_stale["id"])
                job = db.execute(select(RunJob).where(RunJob.run_id == r_stale["id"])).scalar_one()
                first_cr = db.execute(
                    select(CaseRun).where(CaseRun.run_id == r_stale["id"]).limit(1)
                ).scalar_one()
                run.status = RunStatus.RUNNING
                job.job_status = JobStatus.CLAIMED
                job.worker_id = "dead-worker"
                job.lease_expires_at = utc_now() - timedelta(seconds=10)
                first_cr.status = CaseRunStatus.RUNNING
                stale_cr_id = first_cr.id

            w3 = EvaluationWorker(factory, worker_id="recovery-worker")
            assert w3.process_one_job() is True
            with factory() as db:
                recovered = db.get(CaseRun, stale_cr_id)
                assert recovered is not None and recovered.status == CaseRunStatus.INTERRUPTED

            # Verify cancellation on queued run
            r_cancel = client.post(
                f"/api/v1/projects/{proj_id}/runs",
                json={
                    "target_version_id": tv["id"],
                    "dataset_version_id": dv["id"],
                    "evaluator_config_id": ec["id"],
                    "max_cases": 1,
                },
                headers=hdr,
            ).json()
            cancelled = client.post(f"/api/v1/runs/{r_cancel['id']}/cancel", headers=hdr).json()
            assert cancelled["status"] == "CANCELLED"
    finally:
        engine.dispose()
