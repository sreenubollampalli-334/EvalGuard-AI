"""Unit tests for EvalGuard Python SDK, CLI exit codes, config validation, and JUnit/JSON reports."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx
import pytest
from evalguard import (
    EvalGuardAPIError,
    EvalGuardAuthError,
    EvalGuardClient,
    EvalGuardConfigError,
    EvalGuardTimeoutError,
)
from evalguard.cli import (
    EXIT_ERROR,
    EXIT_NO_GO,
    EXIT_OK,
    EXIT_REVIEW_NEEDED,
    load_eval_config,
    recommendation_to_exit_code,
)
from evalguard.cli import main as cli_main
from evalguard.reports import build_json_report, render_junit_xml, safe_write_file


def test_sdk_auth_headers_errors_and_no_post_retry() -> None:
    calls: list[tuple[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.url.path == "/api/v1/projects":
            assert req.headers.get("Authorization") == "Bearer test-jwt"
            return httpx.Response(200, json={"items": [{"id": "p1"}], "total": 1, "page": 1, "page_size": 20})
        if req.url.path == "/api/v1/runs/missing":
            return httpx.Response(
                404,
                json={"error": {"code": "run_not_found", "message": "Run missing.", "request_id": "req-42"}},
            )
        if req.url.path == "/api/v1/auth/me":
            return httpx.Response(401, json={"error": {"code": "unauthorized", "message": "Invalid token."}})
        if req.url.path == "/api/v1/projects/p1/runs":
            return httpx.Response(503, json={"error": {"code": "db_down", "message": "Unavailable"}})
        raise AssertionError(f"Unexpected path {req.url.path}")

    with EvalGuardClient("http://testserver", access_token="test-jwt", transport=httpx.MockTransport(handler)) as c:
        res = c.list_projects()
        assert res["items"][0]["id"] == "p1"

        with pytest.raises(EvalGuardAPIError) as e_nf:
            c.get_run("missing")
        assert e_nf.value.error_code == "run_not_found"
        assert e_nf.value.request_id == "req-42"

        with pytest.raises(EvalGuardAuthError):
            c._get_json("/api/v1/auth/me")

        # Non-idempotent POST must NOT auto-retry on 503
        before = len(calls)
        with pytest.raises(EvalGuardAPIError):
            c.create_run("p1", target_version_id="tv", dataset_version_id="dv", evaluator_config_id="ec")
        assert len(calls) - before == 1


def test_sdk_timeout_and_wait_for_run_polling() -> None:
    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=req)

    with EvalGuardClient(
        "http://testserver",
        max_get_retries=0,
        timeout=0.1,
        transport=httpx.MockTransport(timeout_handler),
    ) as c, pytest.raises(EvalGuardTimeoutError):
        c.health()

    statuses = iter(["QUEUED", "RUNNING", "COMPLETED"])

    def poll_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "r1", "status": next(statuses)})

    seen: list[str] = []
    with EvalGuardClient("http://testserver", transport=httpx.MockTransport(poll_handler)) as c:
        run = c.wait_for_run(
            "r1",
            poll_interval_seconds=0.06,
            timeout_seconds=2.0,
            on_progress=lambda r: seen.append(r["status"]),
        )
    assert run["status"] == "COMPLETED"
    assert seen == ["QUEUED", "RUNNING", "COMPLETED"]

    # Poll timeout raises EvalGuardTimeoutError without creating a new run
    created = 0

    def stuck_handler(req: httpx.Request) -> httpx.Response:
        nonlocal created
        if req.method == "POST":
            created += 1
        return httpx.Response(200, json={"id": "r-stuck", "status": "RUNNING"})

    with EvalGuardClient("http://testserver", transport=httpx.MockTransport(stuck_handler)) as c:
        with pytest.raises(EvalGuardTimeoutError):
            c.wait_for_run("r-stuck", poll_interval_seconds=0.06, timeout_seconds=0.1)
    assert created == 0


def test_sdk_cancel_compare_and_report_download() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/v1/runs/r1/cancel":
            return httpx.Response(200, json={"id": "r1", "status": "CANCELLED"})
        if req.url.path == "/api/v1/projects/p1/comparisons":
            return httpx.Response(201, json={"id": "cmp1"})
        if req.url.path == "/api/v1/reports/rep1/download":
            return httpx.Response(
                200,
                content=b'{"ok":true}',
                headers={"Content-Type": "application/json", "X-Report-SHA256": "abc123"},
            )
        raise AssertionError(req.url.path)

    with EvalGuardClient("http://testserver", access_token="t", transport=httpx.MockTransport(handler)) as c:
        assert c.cancel_run("r1")["status"] == "CANCELLED"
        assert c.compare_runs("p1", baseline_run_id="b", candidate_run_id="c")["id"] == "cmp1"
        body, ctype, sha = c.download_report("rep1")
        assert body == b'{"ok":true}'
        assert "json" in ctype
        assert sha == "abc123"


def test_cli_config_validation_exit_codes_and_help(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert recommendation_to_exit_code("ELIGIBLE") == EXIT_OK
    assert recommendation_to_exit_code("NO_GO") == EXIT_NO_GO
    assert recommendation_to_exit_code("REVIEW_NEEDED") == EXIT_REVIEW_NEEDED
    assert recommendation_to_exit_code("UNKNOWN") == EXIT_ERROR

    bad_cfg = tmp_path / "bad.json"
    bad_cfg.write_text(json.dumps({"project_id": "p1", "api_key": "forbidden-secret"}), encoding="utf-8")
    with pytest.raises(EvalGuardConfigError):
        load_eval_config(str(bad_cfg))

    with pytest.raises(SystemExit) as exc:
        cli_main(["--help"])
    assert exc.value.code == 0
    assert "evaluate" in capsys.readouterr().out

    # Missing credentials fail cleanly with EXIT_ERROR (3)
    with pytest.raises(SystemExit) as exc2:
        cli_main(["projects", "list"])
    assert exc2.value.code == EXIT_ERROR


def test_json_and_escaped_junit_reports_preserve_incomplete(tmp_path: Path) -> None:
    report = build_json_report(
        project_id="proj-1",
        baseline_run={"id": "b1", "target_version_id": "tv1", "dataset_sha256": "ds1", "evaluator_sha256": "ev1"},
        candidate_run={
            "id": "c1",
            "mode": "MOCK_AGENT_SANDBOX",
            "target_version_id": "tv2",
            "dataset_sha256": "ds1",
            "evaluator_sha256": "ev1",
            "summary": {"total_cases": 3, "critical_failed_assertions": 1, "evaluation_coverage": 0.67},
        },
        comparison={"id": "cmp1", "algorithm_version": "v1", "immutable_summary_json": {"matched_cases": 3, "regression_count": 1}},
        comparison_cases=[
            {"test_case_id": "case<ok>", "baseline_status": "PASSED", "candidate_status": "PASSED", "classification": "STABLE_PASS", "criticality": "LOW"},
            {"test_case_id": "case<reg>", "baseline_status": "PASSED", "candidate_status": "FAILED", "classification": "REGRESSION", "criticality": "CRITICAL"},
            {"test_case_id": "case<blocked>", "baseline_status": "PASSED", "candidate_status": "PROVIDER_BLOCKED", "classification": "INCOMPLETE", "criticality": "HIGH"},
        ],
        decision={"id": "d1", "release_policy_id": "pol1", "recommendation": "NO_GO", "reasons_json": [{"code": "reg"}], "sign_off_status": "PENDING"},
        exit_code=1,
    )
    assert report["counts"]["incomplete_or_unresolved"] == 1
    assert report["exit_code"] == 1

    xml_str = render_junit_xml(report)
    root = ET.fromstring(xml_str)
    assert root.attrib["tests"] == "3"
    assert root.attrib["failures"] == "1"
    assert root.attrib["errors"] == "1"
    assert root.attrib["skipped"] == "0"

    target = tmp_path / "out.xml"
    safe_write_file(target, xml_str)
    with pytest.raises(FileExistsError):
        safe_write_file(target, xml_str, overwrite=False)
