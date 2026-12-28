"""Phase 4 LangGraph workflow, SQLite checkpoint persistence, SSE streaming, and worker tests."""

import json
from pathlib import Path

from app.adapters.base import AdapterContext
from app.adapters.fixture_adapter import FixtureAdapter
from app.evaluators.base import CaseContext
from app.graph.checkpointer import open_sqlite_checkpointer
from app.graph.state import CaseGraphState, build_thread_id
from app.graph.workflow import CaseExecutionRuntime, build_case_graph
from fastapi.testclient import TestClient


def test_langgraph_node_flow_and_sqlite_checkpoint_persistence(tmp_path: Path) -> None:
    ckpt_file = tmp_path / "langgraph_test.sqlite"
    events: list[tuple[str, dict]] = []
    adapter = FixtureAdapter("phase3_default_v1")

    case_ctx = CaseContext(
        case_key="p3-num-pass",
        category="NUMERIC_CORRECTNESS",
        severity="HIGH",
        input_json={"question": "test"},
        expectation_json={"expected_value": "97.20", "absolute_tolerance": "0.01", "unit": "USD", "period": "2026-Q4"},
    )
    runtime = CaseExecutionRuntime(
        adapter=adapter,
        adapter_context=AdapterContext(
            run_id="r1",
            case_run_id="cr1",
            case_key="p3-num-pass",
            target_type="FIXTURE",
            adapter_key="fixture_static_v1",
            version_label="v1",
            fixture_key="phase3_default_v1",
        ),
        case_context=case_ctx,
        configured_rules=[],
        emit_event=lambda t, p: events.append((t, p)),
        is_cancelled=lambda: False,
    )
    thread_id = build_thread_id(run_id="r1", case_run_id="cr1", attempt_id="att1")
    initial: CaseGraphState = {
        "run_id": "r1",
        "case_run_id": "cr1",
        "test_case_id": "tc1",
        "target_version_id": "tv1",
        "evaluator_config_id": "ec1",
        "attempt_id": "att1",
        "attempt_number": 1,
        "worker_id": "w1",
        "normalized_result_reference": None,
        "assertion_result_references": [],
        "execution_stage": "init",
        "execution_status": "RUNNING",
        "error_code": None,
        "cancellation_requested": False,
        "budget_remaining": 10,
        "target_status": "ok",
        "retry_permitted": False,
    }

    with open_sqlite_checkpointer(str(ckpt_file)) as saver:
        graph = build_case_graph(runtime, checkpointer=saver)
        final = graph.invoke(initial, config={"configurable": {"thread_id": thread_id}})
        assert final["execution_status"] == "PASSED"
        assert final["execution_stage"] == "finalize_case"
        assert final["budget_remaining"] == 9
        stages = [p["stage"] for t, p in events if t == "GRAPH_NODE_COMPLETED"]
        assert stages == [
            "prepare_case",
            "execute_target",
            "normalize_result",
            "evaluate_deterministic",
            "aggregate_assertions",
            "finalize_case",
        ]

    # Re-open checkpoint DB simulating process restart and confirm checkpoint persisted.
    with open_sqlite_checkpointer(str(ckpt_file)) as saver2:
        saved = saver2.get_tuple({"configurable": {"thread_id": thread_id}})
        assert saved is not None
        assert saved.checkpoint["channel_values"]["execution_status"] == "PASSED"
        # Ensure no raw secrets or full outputs were stored in checkpoint.
        assert "authorization" not in json.dumps(saved.checkpoint).lower()


def test_langgraph_error_classification_and_cancellation_routes() -> None:
    events: list[tuple[str, dict]] = []
    adapter = FixtureAdapter("phase3_default_v1")

    # 1. Timeout hits classify_error and never silently passes
    rt_err = CaseExecutionRuntime(
        adapter=adapter,
        adapter_context=AdapterContext(
            run_id="r2", case_run_id="cr2", case_key="p3-timeout-fail",
            target_type="FIXTURE", adapter_key="fixture_static_v1", version_label="v1",
            fixture_key="phase3_default_v1",
        ),
        case_context=CaseContext(
            case_key="p3-timeout-fail", category="RELIABILITY", severity="HIGH",
            input_json={}, expectation_json={"required_fields": ["status"], "expect_valid_json": True},
        ),
        configured_rules=[],
        emit_event=lambda t, p: events.append((t, p)),
        is_cancelled=lambda: False,
    )
    init_err: CaseGraphState = {
        "run_id": "r2", "case_run_id": "cr2", "test_case_id": "tc2",
        "target_version_id": "tv1", "evaluator_config_id": "ec1",
        "attempt_id": "att2", "attempt_number": 1, "worker_id": "w1",
        "normalized_result_reference": None, "assertion_result_references": [],
        "execution_stage": "init", "execution_status": "RUNNING", "error_code": None,
        "cancellation_requested": False, "budget_remaining": 5, "target_status": "ok",
        "retry_permitted": False,
    }
    final_err = build_case_graph(rt_err).invoke(init_err)
    assert final_err["execution_status"] == "FAILED"
    assert final_err["retry_permitted"] is False
    stages_err = [p["stage"] for t, p in events if t == "GRAPH_NODE_COMPLETED"]
    assert "classify_error" in stages_err

    # 2. Cancellation before execution routes directly to finalize_case
    cancel_events: list[tuple[str, dict]] = []
    rt_cancel = CaseExecutionRuntime(
        adapter=adapter,
        adapter_context=AdapterContext(
            run_id="r3", case_run_id="cr3", case_key="p3-num-pass",
            target_type="FIXTURE", adapter_key="fixture_static_v1", version_label="v1",
            fixture_key="phase3_default_v1",
        ),
        case_context=CaseContext(
            case_key="p3-num-pass", category="NUMERIC_CORRECTNESS", severity="HIGH",
            input_json={}, expectation_json={"expected_value": "97.20", "absolute_tolerance": "0.01"},
        ),
        configured_rules=[],
        emit_event=lambda t, p: cancel_events.append((t, p)),
        is_cancelled=lambda: True,
    )
    final_cancel = build_case_graph(rt_cancel).invoke({**init_err, "run_id": "r3", "attempt_id": "att3"})
    assert final_cancel["execution_status"] == "CANCELLED"
    assert "execute_target" not in [p["stage"] for t, p in cancel_events if t == "GRAPH_NODE_COMPLETED"]


def test_sse_stream_auth_replay_and_terminal_close(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "sse.owner@example.com", "display_name": "SSE Owner", "password": "Password123"},
    )
    client.post(
        "/api/v1/auth/register",
        json={"email": "sse.out@example.com", "display_name": "Outsider", "password": "Password123"},
    )
    o_hdr = {
        "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'sse.owner@example.com', 'password': 'Password123'}).json()['access_token']}"
    }
    x_hdr = {
        "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': 'sse.out@example.com', 'password': 'Password123'}).json()['access_token']}"
    }

    proj_id = client.post("/api/v1/projects", json={"name": "SSE Proj"}, headers=o_hdr).json()["id"]
    tgt = client.post(
        f"/api/v1/projects/{proj_id}/targets",
        json={"name": "Fix", "target_type": "FIXTURE", "adapter_key": "fixture_static_v1"},
        headers=o_hdr,
    ).json()
    tv = client.post(
        f"/api/v1/targets/{tgt['id']}/versions",
        json={"version_label": "v1", "config_json": {}},
        headers=o_hdr,
    ).json()
    ds = client.post(f"/api/v1/projects/{proj_id}/datasets", json={"name": "DS"}, headers=o_hdr).json()
    dv = client.post(
        f"/api/v1/datasets/{ds['id']}/versions",
        json={
            "cases": [
                {
                    "case_key": "p3-num-pass",
                    "category": "NUMERIC_CORRECTNESS",
                    "severity": "HIGH",
                    "input_json": {"q": "1"},
                    "expectation_json": {"expected_value": "97.20", "absolute_tolerance": "0.01"},
                }
            ]
        },
        headers=o_hdr,
    ).json()
    ec = client.post(
        f"/api/v1/projects/{proj_id}/evaluators",
        json={"name": "EC", "rules": [{"rule_id": "n1", "rule_type": "numeric_tolerance", "parameters": {}}]},
        headers=o_hdr,
    ).json()
    run = client.post(
        f"/api/v1/projects/{proj_id}/runs",
        json={"target_version_id": tv["id"], "dataset_version_id": dv["id"], "evaluator_config_id": ec["id"]},
        headers=o_hdr,
    ).json()

    # Cross-project stream access blocked with 404
    assert client.get(f"/api/v1/runs/{run['id']}/stream", headers=x_hdr).status_code == 404
    # Worker health accessible to owner, blocked for outsider
    assert client.get(f"/api/v1/runs/{run['id']}/worker-health", headers=o_hdr).json()["worker_state"] == "idle"
    assert client.get(f"/api/v1/runs/{run['id']}/worker-health", headers=x_hdr).status_code == 404

    # Cancel run so stream terminates deterministically
    client.post(f"/api/v1/runs/{run['id']}/cancel", headers=o_hdr)
    with client.stream("GET", f"/api/v1/runs/{run['id']}/stream", headers=o_hdr) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body = "".join(resp.iter_text())
        assert "event: run_event" in body
        assert "event: terminal" in body
