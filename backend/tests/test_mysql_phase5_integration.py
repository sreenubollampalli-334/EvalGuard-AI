"""Real MySQL 8 Phase 5 end-to-end integration test on evalguard_test."""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.database.session import EXPECTED_SCHEMA_REVISION, create_db_engine
from app.main import create_app
from app.worker import EvaluationWorker
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

TEST_DB_NAME = os.environ.get("TEST_MYSQL_DATABASE", "").strip()

pytestmark = pytest.mark.skipif(
    not TEST_DB_NAME or TEST_DB_NAME == "evalguard" or not TEST_DB_NAME.endswith("_test"),
    reason="Set TEST_MYSQL_DATABASE=evalguard_test to run isolated MySQL Phase 5 tests.",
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


def test_mysql_phase5_migration_reversibility() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    url = _url()
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={url.render_as_string(hide_password=False)}"]})()

    command.upgrade(cfg, "head")
    engine = create_db_engine(get_settings().model_copy(update={"MYSQL_DATABASE": TEST_DB_NAME}))
    try:
        tables = set(inspect(engine).get_table_names())
        expected = {
            "comparisons",
            "comparison_results",
            "release_policies",
            "reviews",
            "release_decisions",
            "reports",
        }
        assert expected.issubset(tables)
        with engine.connect() as c:
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
                EXPECTED_SCHEMA_REVISION
            )
        command.downgrade(cfg, "0003_phase3_eval_engine")
        assert "comparisons" not in inspect(engine).get_table_names()
        command.upgrade(cfg, "head")
        assert "comparisons" in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_mysql_controlled_regression_gate_review_and_reports() -> None:
    settings = get_settings().model_copy(
        update={"MYSQL_DATABASE": TEST_DB_NAME, "APP_ENV": "test", "COOKIE_SECURE": False}
    )
    engine = create_db_engine(settings)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=settings, engine=engine)
    repo_root = Path(__file__).resolve().parents[2]
    ds_jsonl = (repo_root / "evaluation" / "datasets" / "dev" / "phase5_comparison_dataset.jsonl").read_text(
        encoding="utf-8"
    )

    try:
        with TestClient(app) as client:
            for email, name in [
                ("p5.owner@example.com", "Owner"),
                ("p5.dev@example.com", "Dev"),
                ("p5.rev@example.com", "Reviewer"),
            ]:
                client.post(
                    "/api/v1/auth/register",
                    json={"email": email, "display_name": name, "password": "Password123"},
                )
            o_hdr = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'p5.owner@example.com', 'password': 'Password123'}).json()['access_token']}"}
            d_hdr = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'p5.dev@example.com', 'password': 'Password123'}).json()['access_token']}"}
            r_hdr = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'p5.rev@example.com', 'password': 'Password123'}).json()['access_token']}"}

            proj_id = client.post("/api/v1/projects", json={"name": "P5 Gov"}, headers=o_hdr).json()["id"]
            client.post(f"/api/v1/projects/{proj_id}/members", json={"email": "p5.dev@example.com", "role": "DEVELOPER"}, headers=o_hdr)
            client.post(f"/api/v1/projects/{proj_id}/members", json={"email": "p5.rev@example.com", "role": "REVIEWER"}, headers=o_hdr)

            tgt = client.post(
                f"/api/v1/projects/{proj_id}/targets",
                json={"name": "RefundFlow", "target_type": "FIXTURE", "adapter_key": "fixture_static_v1"},
                headers=o_hdr,
            ).json()
            tv_base = client.post(f"/api/v1/targets/{tgt['id']}/versions", json={"version_label": "base-v1", "config_json": {"v": 1}}, headers=o_hdr).json()
            tv_bad = client.post(f"/api/v1/targets/{tgt['id']}/versions", json={"version_label": "cand-v2-bad", "config_json": {"v": 2}}, headers=o_hdr).json()
            tv_fix = client.post(f"/api/v1/targets/{tgt['id']}/versions", json={"version_label": "cand-v3-fix", "config_json": {"v": 3}}, headers=o_hdr).json()

            ds = client.post(f"/api/v1/projects/{proj_id}/datasets", json={"name": "P5 DS"}, headers=o_hdr).json()
            dv = client.post(f"/api/v1/datasets/{ds['id']}/import", json={"format": "jsonl", "content": ds_jsonl, "label": "v1"}, headers=o_hdr).json()
            ec = client.post(
                f"/api/v1/projects/{proj_id}/evaluators",
                json={"name": "P5 Gate", "rules": [{"rule_id": "n1", "rule_type": "numeric_tolerance", "parameters": {}}]},
                headers=o_hdr,
            ).json()

            # Policy rejecting disabling critical gates
            assert (
                client.post(
                    f"/api/v1/projects/{proj_id}/release-policies",
                    json={"name": "Unsafe", "block_on_critical_failure": False},
                    headers=o_hdr,
                ).status_code
                == 422
            )
            policy = client.post(
                f"/api/v1/projects/{proj_id}/release-policies",
                json={"name": "Strict Gate", "min_evaluation_coverage": 1.0, "min_decided_pass_rate": 0.9, "max_regressions": 0},
                headers=o_hdr,
            ).json()

            # Run baseline, defective candidate, and fixed candidate via real worker
            worker = EvaluationWorker(factory, worker_id="p5-worker")
            base_run = client.post(
                f"/api/v1/projects/{proj_id}/runs",
                json={"target_version_id": tv_base["id"], "dataset_version_id": dv["id"], "evaluator_config_id": ec["id"], "budget": {"fixture_key": "phase5_baseline_v1"}},
                headers=o_hdr,
            ).json()
            assert worker.process_one_job() is True

            bad_run = client.post(
                f"/api/v1/projects/{proj_id}/runs",
                json={"target_version_id": tv_bad["id"], "dataset_version_id": dv["id"], "evaluator_config_id": ec["id"], "budget": {"fixture_key": "phase5_candidate_defective_v2"}},
                headers=o_hdr,
            ).json()
            assert worker.process_one_job() is True

            fix_run = client.post(
                f"/api/v1/projects/{proj_id}/runs",
                json={"target_version_id": tv_fix["id"], "dataset_version_id": dv["id"], "evaluator_config_id": ec["id"], "budget": {"fixture_key": "phase5_candidate_fixed_v3"}},
                headers=o_hdr,
            ).json()
            assert worker.process_one_job() is True

            # Compare baseline vs defective candidate -> 3 regressions, 1 improvement, 1 new critical failure
            comp_bad = client.post(
                f"/api/v1/projects/{proj_id}/comparisons",
                json={"baseline_run_id": base_run["id"], "candidate_run_id": bad_run["id"]},
                headers=d_hdr,
            )
            assert comp_bad.status_code == 201
            s_bad = comp_bad.json()["immutable_summary_json"]
            assert s_bad["regression_count"] == 3
            assert s_bad["improvement_count"] == 1
            assert s_bad["unchanged_pass_count"] == 1
            assert s_bad["newly_introduced_critical_failures"] == 1

            # Gate returns NO_GO and blocks human APPROVED override
            dec_bad = client.post(
                f"/api/v1/comparisons/{comp_bad.json()['id']}/release-decisions",
                json={"release_policy_id": policy["id"]},
                headers=d_hdr,
            ).json()
            assert dec_bad["recommendation"] == "NO_GO"
            assert (
                client.post(
                    f"/api/v1/release-decisions/{dec_bad['id']}/sign-off",
                    json={"sign_off_status": "APPROVED", "reason": "Trying to override"},
                    headers=r_hdr,
                ).status_code
                == 409
            )

            # Append-only review + optimistic concurrency conflict
            cases_bad = client.get(f"/api/v1/runs/{bad_run['id']}/cases", headers=r_hdr).json()["items"]
            target_cr = cases_bad[0]["id"]
            rev1 = client.post(
                f"/api/v1/case-runs/{target_cr}/reviews",
                json={"decision": "REJECTED", "reason": "Confirmed regression", "expected_review_version": 0},
                headers=r_hdr,
            )
            assert rev1.status_code == 201
            assert (
                client.post(
                    f"/api/v1/case-runs/{target_cr}/reviews",
                    json={"decision": "ACCEPTED", "reason": "Stale version", "expected_review_version": 0},
                    headers=r_hdr,
                ).status_code
                == 409
            )

            # Compare baseline vs fixed candidate -> ELIGIBLE; reviewer approves, developer rejected (403)
            comp_fix = client.post(
                f"/api/v1/projects/{proj_id}/comparisons",
                json={"baseline_run_id": base_run["id"], "candidate_run_id": fix_run["id"]},
                headers=d_hdr,
            ).json()
            assert comp_fix["immutable_summary_json"]["regression_count"] == 0
            assert comp_fix["immutable_summary_json"]["improvement_count"] == 1
            dec_fix = client.post(
                f"/api/v1/comparisons/{comp_fix['id']}/release-decisions",
                json={"release_policy_id": policy["id"]},
                headers=d_hdr,
            ).json()
            assert dec_fix["recommendation"] == "ELIGIBLE"
            assert (
                client.post(
                    f"/api/v1/release-decisions/{dec_fix['id']}/sign-off",
                    json={"sign_off_status": "APPROVED", "reason": "Self approve"},
                    headers=d_hdr,
                ).status_code
                == 403
            )
            signed = client.post(
                f"/api/v1/release-decisions/{dec_fix['id']}/sign-off",
                json={"sign_off_status": "APPROVED", "reason": "All mandatory gates satisfied."},
                headers=r_hdr,
            )
            assert signed.status_code == 200
            assert signed.json()["sign_off_status"] == "APPROVED"

            # JSON & escaped HTML reports downloadable with hash header
            rep_html = client.post(
                f"/api/v1/comparisons/{comp_bad.json()['id']}/reports",
                json={"format": "html", "release_decision_id": dec_bad["id"]},
                headers=d_hdr,
            ).json()
            dl = client.get(f"/api/v1/reports/{rep_html['id']}/download", headers=r_hdr)
            assert dl.status_code == 200
            assert dl.headers["X-Report-SHA256"] == rep_html["content_hash"]
            assert "NO_GO" in dl.text
    finally:
        engine.dispose()
