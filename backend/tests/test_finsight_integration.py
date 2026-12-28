"""Phase 6 tests: FinSight AI adapters, replay artifacts, financial tool args, and mode gating."""

import json
from pathlib import Path

import httpx
import pytest
from app.adapters.base import AdapterContext, NormalizedResult, ToolEvent
from app.adapters.finsight_adapter import (
    FinSightLiveLocalAdapter,
    FinSightReplayAdapter,
    resolve_finsight_replay_file,
    validate_loopback_base_url,
)
from app.core.config import REPO_ROOT, Settings
from app.core.errors import BadRequestError
from app.evaluators.base import AssertionVerdict, CaseContext
from app.evaluators.tool_policy import RequiredToolEvaluator
from app.worker import EvaluationWorker
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker


def _live_settings(*, enabled: bool = True, base_url: str = "http://127.0.0.1:8001") -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="EvalGuard AI Test",
        APP_ENV="test",
        APP_SECRET_KEY="test-app-secret-key-for-unit-tests-only",
        JWT_SECRET="test-jwt-secret-key-for-unit-tests-only",
        MYSQL_PASSWORD="unit-test-placeholder-not-used",
        ENABLE_FINSIGHT_LIVE=enabled,
        FINSIGHT_BASE_URL=base_url,
        FINSIGHT_ACCESS_TOKEN="super-secret-finsight-token-should-never-leak",
        FINSIGHT_CONNECT_TIMEOUT_SECONDS=2.0,
        FINSIGHT_RESEARCH_TIMEOUT_SECONDS=5.0,
        FINSIGHT_MAX_POLL_ATTEMPTS=3,
        FINSIGHT_POLL_INTERVAL_SECONDS=0.1,
    )


def _ctx(case_key: str) -> AdapterContext:
    return AdapterContext(
        run_id="run-1",
        case_run_id="cr-1",
        case_key=case_key,
        target_type="FINSIGHT",
        adapter_key="finsight_replay_v1",
        version_label="v1",
    )


def test_validate_loopback_base_url_security() -> None:
    assert validate_loopback_base_url("http://127.0.0.1:8001/") == "http://127.0.0.1:8001"
    assert validate_loopback_base_url("http://localhost:8001") == "http://localhost:8001"
    assert validate_loopback_base_url("http://[::1]:8001") == "http://[::1]:8001"

    for bad_url in [
        "",
        "https://evil.example.com",
        "http://169.254.169.254/latest/meta-data",
        "file:///etc/passwd",
        "http://user:pass@127.0.0.1:8001",
    ]:
        with pytest.raises(BadRequestError):
            validate_loopback_base_url(bad_url)


def test_resolve_finsight_replay_file_rejects_traversal() -> None:
    assert resolve_finsight_replay_file("finsight_replay_baseline_v1").exists()
    assert resolve_finsight_replay_file("finsight_replay_defective_v2").exists()
    for bad in ["../secret", "a/b", "a\\b", "nonexistent_key", ""]:
        with pytest.raises(BadRequestError):
            resolve_finsight_replay_file(bad)


def test_finsight_replay_adapter_baseline_and_defective_provenance() -> None:
    baseline = FinSightReplayAdapter("finsight_replay_baseline_v1")
    res = baseline.run(_ctx("FSA-001"), {"question": "Apple FY2026 revenue"})
    assert res.target_status == "ok"
    assert res.output["value"] == "478834000000"
    assert res.output["unit"] == "USD"
    assert res.output["period"] == "FY2026"
    assert res.citation_ids == ["0000320193-26-000026"]
    assert res.usage is None  # Unknown usage remains None, never fabricated 0
    assert res.evidence_metadata["mode"] == "FINSIGHT_REPLAY"
    assert res.evidence_metadata["deliberately_modified"] is False
    assert res.tool_events[0].tool_name == "get_financial_metric"

    missing = baseline.run(_ctx("NO-SUCH-CASE"), {})
    assert missing.target_status == "error"
    assert missing.error_code == "replay_entry_missing"

    defective = FinSightReplayAdapter("finsight_replay_defective_v2")
    dres = defective.run(_ctx("FSA-001"), {})
    assert dres.evidence_metadata["deliberately_modified"] is True
    assert dres.output["value"] != "478834000000"


def test_finsight_live_local_disabled_by_default() -> None:
    with pytest.raises(BadRequestError) as exc_info:
        FinSightLiveLocalAdapter(_live_settings(enabled=False))
    assert exc_info.value.code == "finsight_live_disabled"


def test_finsight_live_local_happy_path_mock_transport() -> None:
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        assert request.headers.get("Authorization") == "Bearer super-secret-finsight-token-should-never-leak"
        if request.method == "POST" and request.url.path == "/api/research":
            return httpx.Response(202, json={"research_id": "res-123", "status": "queued"})
        if request.method == "GET" and request.url.path == "/api/research/res-123":
            return httpx.Response(200, json={"research_id": "res-123", "status": "completed"})
        if request.method == "GET" and request.url.path == "/api/reports/res-123":
            return httpx.Response(
                200,
                json={
                    "status": "completed",
                    "executive_summary": "AAPL FY2026 revenue was $478.83B.",
                    "financial_metrics": [
                        {"value": "478834000000", "unit": "USD", "fiscal_year": 2026}
                    ],
                    "citations": [{"accession_number": "0000320193-26-000026"}],
                    "execution_statistics": {"total_tokens": 350},
                    "model_id": "openai/gpt-oss-120b",
                },
            )
        if request.method == "GET" and request.url.path == "/api/research/res-123/events":
            return httpx.Response(
                200,
                json={
                    "events": [
                        # Real FinSight events are 0-indexed (sequence=0)
                        {"sequence": 0, "agent_name": "financial_agent", "event_type": "tool_completed"}
                    ]
                },
            )
        return httpx.Response(404)

    adapter = FinSightLiveLocalAdapter(
        _live_settings(enabled=True),
        transport=httpx.MockTransport(handler),
    )
    res = adapter.run(_ctx("FSA-001"), {"question": "Apple FY2026 revenue", "tickers": ["AAPL"], "fiscal_year": 2026})
    assert res.target_status == "ok"
    assert res.output["value"] == "478834000000"
    assert res.citation_ids == ["0000320193-26-000026"]
    assert res.usage == {"total_tokens": 350}
    assert res.evidence_metadata["mode"] == "FINSIGHT_LIVE_LOCAL"
    assert res.evidence_metadata["external_research_id"] == "res-123"
    assert "super-secret-finsight-token" not in json.dumps(res.model_dump(mode="json"))
    assert calls[0] == ("POST", "/api/research")


def test_finsight_live_local_error_handling_and_single_dispatch() -> None:
    def make_adapter(fn) -> FinSightLiveLocalAdapter:
        return FinSightLiveLocalAdapter(_live_settings(enabled=True), transport=httpx.MockTransport(fn))

    # Redirect rejection
    r_redir = make_adapter(lambda req: httpx.Response(302, headers={"Location": "https://evil.example"}))
    assert r_redir.run(_ctx("FSA-001"), {}).error_code == "redirect_rejected"

    # Auth failure
    r_auth = make_adapter(lambda req: httpx.Response(401, json={"detail": "unauthorized"}))
    assert r_auth.run(_ctx("FSA-001"), {}).error_code == "finsight_auth_failed"

    # Rate limit
    r_429 = make_adapter(lambda req: httpx.Response(429, json={"detail": "rate limited"}))
    assert r_429.run(_ctx("FSA-001"), {}).error_code == "finsight_rate_limited"

    # Malformed JSON
    r_bad = make_adapter(lambda req: httpx.Response(202, text="not-json"))
    assert r_bad.run(_ctx("FSA-001"), {}).error_code == "invalid_json_response"

    # Connection error
    def _conn_err(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    assert make_adapter(_conn_err).run(_ctx("FSA-001"), {}).error_code == "finsight_connection_error"

    # Unknown completion max polls — MUST only dispatch POST /api/research once
    post_count = 0

    def _never_finishes(req: httpx.Request) -> httpx.Response:
        nonlocal post_count
        if req.method == "POST":
            post_count += 1
            return httpx.Response(202, json={"research_id": "res-stuck", "status": "running"})
        return httpx.Response(200, json={"research_id": "res-stuck", "status": "running"})

    res_stuck = make_adapter(_never_finishes).run(_ctx("FSA-001"), {})
    assert post_count == 1
    assert res_stuck.target_status == "timeout"
    assert res_stuck.error_code == "unknown_completion_max_polls"


def test_required_tool_financial_args_validation() -> None:
    evaluator = RequiredToolEvaluator()
    case = CaseContext(
        case_key="FIN-TOOL-1",
        category="TOOL_BEHAVIOR",
        severity="CRITICAL",
        input_json={},
        expectation_json={
            "required_tool": "get_financial_metric",
            "required_tool_args": {"ticker": "AAPL", "metric": "revenue", "fiscal_year": 2026},
        },
    )
    ok_res = NormalizedResult(
        tool_events=[
            ToolEvent(
                sequence=1,
                tool_name="get_financial_metric",
                event_type="tool_completed",
                sanitized_args={"ticker": "aapl", "metric": "revenue", "fiscal_year": 2026},
            )
        ]
    )
    assert evaluator.check(case, ok_res, {}).verdict == AssertionVerdict.PASS

    wrong_year = NormalizedResult(
        tool_events=[
            ToolEvent(
                sequence=1,
                tool_name="get_financial_metric",
                event_type="tool_completed",
                sanitized_args={"ticker": "AAPL", "metric": "revenue", "fiscal_year": 2025},
            )
        ]
    )
    assert evaluator.check(case, wrong_year, {}).verdict == AssertionVerdict.FAIL

    missing_args = NormalizedResult(
        tool_events=[
            ToolEvent(
                sequence=1,
                tool_name="get_financial_metric",
                event_type="tool_completed",
                sanitized_args=None,
            )
        ]
    )
    assert evaluator.check(case, missing_args, {}).verdict == AssertionVerdict.FAIL


def _register_and_login(client: TestClient, email: str = "finsight-qa@example.com") -> str:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword!123", "display_name": "FinSight QA"},
    )
    assert reg.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword!123"})
    assert login.status_code == 200
    return login.json()["access_token"]


def test_finsight_live_local_sequence_validation_and_ordering() -> None:
    adapter = FinSightLiveLocalAdapter(_live_settings(enabled=True))
    base_report = {
        "status": "completed",
        "executive_summary": "OK",
        "financial_metrics": [{"value": "100", "unit": "USD", "fiscal_year": 2026}],
        "citations": [{"accession_number": "0000320193-26-000026"}],
    }

    # 1. Zero-indexed sorted source sequences preserved
    r_ok = adapter._normalize_report(
        base_report,
        [
            {"sequence": 0, "agent_name": "workflow", "event_type": "research_started"},
            {"sequence": 1, "agent_name": "planner", "event_type": "plan_created"},
            {"sequence": 2, "agent_name": "financial_agent", "event_type": "tool_completed"},
        ],
        "res-seq-ok",
        10,
    )
    assert r_ok.target_status == "ok"
    assert [e.sequence for e in r_ok.tool_events] == [1, 2, 3]
    assert r_ok.evidence_metadata["source_event_sequences"] == [0, 1, 2]
    assert r_ok.evidence_metadata["source_events_in_order"] is True

    # 2. Out-of-order source sequences sorted deterministically and flagged truthfully
    r_unsorted = adapter._normalize_report(
        base_report,
        [
            {"sequence": 2, "agent_name": "c", "event_type": "ev_c"},
            {"sequence": 0, "agent_name": "a", "event_type": "ev_a"},
            {"sequence": 1, "agent_name": "b", "event_type": "ev_b"},
        ],
        "res-seq-unsorted",
        10,
    )
    assert r_unsorted.target_status == "ok"
    assert [e.sequence for e in r_unsorted.tool_events] == [1, 2, 3]
    assert [e.event_type for e in r_unsorted.tool_events] == ["ev_a", "ev_b", "ev_c"]
    assert r_unsorted.evidence_metadata["source_events_in_order"] is False

    # 3. Duplicate source sequences rejected (never silently flattened)
    r_dup = adapter._normalize_report(
        base_report,
        [
            {"sequence": 0, "agent_name": "a", "event_type": "ev_a"},
            {"sequence": 0, "agent_name": "b", "event_type": "ev_b"},
        ],
        "res-seq-dup",
        10,
    )
    assert r_dup.target_status == "malformed"
    assert r_dup.error_code == "normalization_validation_error"
    assert r_dup.evidence_metadata["validation_detail"] == "duplicate_source_event_sequence"

    # 4. Missing, negative, and bool sequences rejected
    for bad_seq in [None, -1, "0", True]:
        r_bad = adapter._normalize_report(
            base_report,
            [{"sequence": bad_seq, "agent_name": "a", "event_type": "ev_a"}],
            "res-seq-bad",
            10,
        )
        assert r_bad.target_status == "malformed"
        assert r_bad.error_code == "normalization_validation_error"
        assert r_bad.evidence_metadata["validation_detail"] == "invalid_source_event_sequence"


def test_finsight_replay_end_to_end_and_comparison_gating(
    client: TestClient, sqlite_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Isolate ENABLE_FINSIGHT_LIVE gating from developer's local .env
    monkeypatch.setattr(
        "app.services.run_service.get_settings",
        lambda: _live_settings(enabled=False),
    )
    token = _register_and_login(client)
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Create project
    proj = client.post("/api/v1/projects", json={"name": "FinSight Phase 6"}, headers=headers)
    assert proj.status_code == 201
    project_id = proj.json()["id"]

    # 2. Create FINSIGHT target + 2 immutable versions
    target = client.post(
        f"/api/v1/projects/{project_id}/targets",
        json={
            "name": "FinSight AI",
            "description": "Authorized local financial research app",
            "target_type": "FINSIGHT",
            "adapter_key": "finsight_replay_v1",
        },
        headers=headers,
    )
    assert target.status_code == 201
    target_id = target.json()["id"]

    tv1 = client.post(
        f"/api/v1/targets/{target_id}/versions",
        json={
            "version_label": "replay-baseline-v1",
            "source_commit": "1796afd5e6ef9942b09bc6ac3c3899287996a070",
            "model_id": "openai/gpt-oss-120b",
            "config_json": {"mode": "FINSIGHT_REPLAY", "replay_key": "finsight_replay_baseline_v1"},
        },
        headers=headers,
    )
    assert tv1.status_code == 201
    tv2 = client.post(
        f"/api/v1/targets/{target_id}/versions",
        json={
            "version_label": "replay-defective-v2",
            "source_commit": "1796afd5e6ef9942b09bc6ac3c3899287996a070",
            "model_id": "openai/gpt-oss-120b",
            "config_json": {"mode": "FINSIGHT_REPLAY", "replay_key": "finsight_replay_defective_v2"},
        },
        headers=headers,
    )
    assert tv2.status_code == 201

    # 3. Create dataset and import real 12-case FinSight JSONL
    ds = client.post(
        f"/api/v1/projects/{project_id}/datasets",
        json={"name": "FinSight Dev 12", "description": "Real FinSight FY2026 metrics"},
        headers=headers,
    )
    assert ds.status_code == 201
    dataset_id = ds.json()["id"]

    jsonl_path: Path = REPO_ROOT / "evaluation" / "datasets" / "dev" / "phase6_finsight_dev.jsonl"
    content = jsonl_path.read_text(encoding="utf-8")
    imp = client.post(
        f"/api/v1/datasets/{dataset_id}/import",
        json={"format": "jsonl", "content": content, "label": "v1"},
        headers=headers,
    )
    assert imp.status_code == 201, imp.text
    dv_id = imp.json()["id"]
    assert imp.json()["case_count"] == 12

    # 4. Create evaluator config (numeric + citation)
    ec = client.post(
        f"/api/v1/projects/{project_id}/evaluators",
        json={
            "name": "FinSight Financial Rules v1",
            "rules": [
                {
                    "rule_id": "num_check",
                    "rule_type": "numeric_tolerance",
                    "severity_on_fail": "CRITICAL",
                },
                {
                    "rule_id": "cite_check",
                    "rule_type": "citation_identifiers",
                    "severity_on_fail": "CRITICAL",
                },
            ],
        },
        headers=headers,
    )
    assert ec.status_code == 201, ec.text
    ec_id = ec.json()["id"]

    # 5. Negative mode/type gating checks
    bad_live = client.post(
        f"/api/v1/projects/{project_id}/runs",
        json={
            "target_version_id": tv1.json()["id"],
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "FINSIGHT_LIVE_LOCAL",
        },
        headers=headers,
    )
    assert bad_live.status_code == 400
    assert bad_live.json()["error"]["code"] == "finsight_live_disabled"

    bad_mode = client.post(
        f"/api/v1/projects/{project_id}/runs",
        json={
            "target_version_id": tv1.json()["id"],
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "OFFLINE_FIXTURE",
        },
        headers=headers,
    )
    assert bad_mode.status_code == 400
    assert bad_mode.json()["error"]["code"] == "unsupported_target_type"

    # 6. Queue baseline and defective replay runs
    r_base = client.post(
        f"/api/v1/projects/{project_id}/runs",
        json={
            "target_version_id": tv1.json()["id"],
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "FINSIGHT_REPLAY",
            "budget": {"replay_key": "finsight_replay_baseline_v1"},
        },
        headers=headers,
    )
    assert r_base.status_code == 202
    base_run_id = r_base.json()["id"]

    r_def = client.post(
        f"/api/v1/projects/{project_id}/runs",
        json={
            "target_version_id": tv2.json()["id"],
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "FINSIGHT_REPLAY",
            "budget": {"replay_key": "finsight_replay_defective_v2"},
        },
        headers=headers,
    )
    assert r_def.status_code == 202
    def_run_id = r_def.json()["id"]

    # Execute both via real EvaluationWorker
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    worker = EvaluationWorker(factory)
    assert worker.process_one_job() is True
    assert worker.process_one_job() is True

    base_detail = client.get(f"/api/v1/runs/{base_run_id}", headers=headers).json()
    def_detail = client.get(f"/api/v1/runs/{def_run_id}", headers=headers).json()
    assert base_detail["status"] == "COMPLETED"
    assert base_detail["summary"]["passed_cases"] == 12
    assert base_detail["summary"]["failed_cases"] == 0
    assert def_detail["status"] == "COMPLETED"
    assert def_detail["summary"]["passed_cases"] == 9
    assert def_detail["summary"]["failed_cases"] == 3

    # 7. Compare baseline vs defective -> 3 regressions -> NO_GO release gate
    comp = client.post(
        f"/api/v1/projects/{project_id}/comparisons",
        json={"baseline_run_id": base_run_id, "candidate_run_id": def_run_id},
        headers=headers,
    )
    assert comp.status_code == 201
    comp_id = comp.json()["id"]
    summary = comp.json()["immutable_summary_json"]
    assert summary["regression_count"] == 3
    assert summary["unchanged_pass_count"] == 9

    policy = client.post(
        f"/api/v1/projects/{project_id}/release-policies",
        json={
            "name": "FinSight Gate v1",
            "min_evaluation_coverage": 1.0,
            "min_decided_pass_rate": 1.0,
            "max_regressions": 0,
            "require_human_review": False,
            "require_release_signoff": True,
        },
        headers=headers,
    )
    assert policy.status_code == 201
    dec = client.post(
        f"/api/v1/comparisons/{comp_id}/release-decisions",
        json={"release_policy_id": policy.json()["id"]},
        headers=headers,
    )
    assert dec.status_code == 201, dec.text
    assert dec.json()["recommendation"] == "NO_GO"
