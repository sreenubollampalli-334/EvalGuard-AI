"""Phase 10 tests: GroqTargetAdapter (mocked transport), rate cards, budget admission, and analytics."""

from decimal import Decimal

import httpx
import pytest
from app.adapters.base import AdapterContext
from app.adapters.llm_provider import GroqTargetAdapter
from app.core.config import Settings
from app.core.errors import BadRequestError
from app.services.analytics_engine import (
    check_budget_admission,
    compute_latency_stats,
    estimate_cost_usd,
)
from fastapi.testclient import TestClient


def _settings(*, enabled: bool = True, key: str = "test-groq-key-never-real", model: str = "llama-3.1-8b-instant") -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="Test",
        APP_ENV="test",
        APP_SECRET_KEY="test-app-secret-key-for-unit-tests-only",
        JWT_SECRET="test-jwt-secret-key-for-unit-tests-only",
        MYSQL_PASSWORD="unit-test-placeholder-not-used",
        ENABLE_LIVE_EVAL=enabled,
        GROQ_API_KEY=key,
        GROQ_MODEL=model,
        MAX_LIVE_MODEL_CALLS=10,
        MAX_RUN_COST_USD=0.05,
        REQUEST_TIMEOUT_SECONDS=5,
    )


def _ctx() -> AdapterContext:
    return AdapterContext(
        run_id="r1",
        case_run_id="c1",
        case_key="K1",
        target_type="MODEL_API",
        adapter_key="model_api_placeholder_v1",
        version_label="v1",
    )


def test_groq_adapter_disabled_and_missing_creds() -> None:
    with pytest.raises(BadRequestError) as e1:
        GroqTargetAdapter(_settings(enabled=False))
    assert e1.value.code == "live_eval_disabled"

    with pytest.raises(BadRequestError) as e2:
        GroqTargetAdapter(_settings(enabled=True, key=""))
    assert e2.value.code == "provider_credentials_missing"

    with pytest.raises(BadRequestError) as e3:
        GroqTargetAdapter(_settings(enabled=True, model=""))
    assert e3.value.code == "provider_model_missing"


def test_groq_adapter_mocked_transport_and_errors() -> None:
    def _ok(req: httpx.Request) -> httpx.Response:
        assert req.headers.get("Authorization") == "Bearer test-groq-key-never-real"
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test-123",
                "model": "llama-3.1-8b-instant",
                "choices": [{"message": {"content": "42"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
            },
        )

    res = GroqTargetAdapter(_settings(), transport=httpx.MockTransport(_ok)).run(_ctx(), {"question": "Answer?"})
    assert res.target_status == "ok"
    assert res.output["answer"] == "42"
    assert res.usage == {"input_tokens": 120, "output_tokens": 30, "total_tokens": 150}
    assert res.evidence_metadata["provider_request_id"] == "chatcmpl-test-123"
    assert "test-groq-key-never-real" not in str(res.model_dump())

    # Missing usage remains None (never fabricated 0)
    def _no_usage(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"id": "x", "model": "m", "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]},
        )

    r_nu = GroqTargetAdapter(_settings(), transport=httpx.MockTransport(_no_usage)).run(_ctx(), {"question": "Q"})
    assert r_nu.usage is None

    # Error mappings
    for code, expected in [(401, "provider_auth_failed"), (404, "unsupported_model"), (429, "provider_rate_limited"), (500, "provider_http_500")]:
        r_err = GroqTargetAdapter(_settings(), transport=httpx.MockTransport(lambda _r, c=code: httpx.Response(c))).run(_ctx(), {})
        assert r_err.error_code == expected

    def _timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timed out", request=req)

    assert GroqTargetAdapter(_settings(), transport=httpx.MockTransport(_timeout)).run(_ctx(), {}).error_code == "provider_timeout"

    r_bad = GroqTargetAdapter(_settings(), transport=httpx.MockTransport(lambda _r: httpx.Response(200, text="not-json"))).run(_ctx(), {})
    assert r_bad.error_code == "invalid_provider_response"


def test_cost_estimation_budget_admission_and_latency_stats() -> None:
    cost, status = estimate_cost_usd(
        input_tokens=1000,
        output_tokens=500,
        input_price_per_million=Decimal("0.50"),
        output_price_per_million=Decimal("1.00"),
    )
    assert status == "ESTIMATED"
    assert cost == Decimal("0.00100000")

    assert estimate_cost_usd(input_tokens=None, output_tokens=10, input_price_per_million=Decimal("1"), output_price_per_million=Decimal("1")) == (None, "MISSING_USAGE")
    assert estimate_cost_usd(input_tokens=10, output_tokens=10, input_price_per_million=None, output_price_per_million=Decimal("1")) == (None, "UNKNOWN_PRICING")

    allowed, v = check_budget_admission(
        planned_cases=25,
        max_model_calls=20,
        planned_judge_calls=5,
        max_judge_calls=20,
        estimated_input_tokens=1000,
        max_input_tokens=50000,
        estimated_output_tokens=500,
        max_output_tokens=10000,
        estimated_cost_usd=None,
        max_run_cost_usd=Decimal("0.0"),
        is_live_paid=True,
    )
    assert allowed is False
    assert len(v) == 2

    ls = compute_latency_stats([10, 20, 30, 40, 50])
    assert ls["sample_count"] == 5
    assert ls["p50_ms"] == 30.0
    assert ls["small_sample_warning"] is True


def test_analytics_status_rate_cards_and_budget_api(client: TestClient) -> None:
    client.post("/api/v1/auth/register", json={"email": "p10@example.com", "password": "StrongPassword!123", "display_name": "P10"})
    tok = client.post("/api/v1/auth/login", json={"email": "p10@example.com", "password": "StrongPassword!123"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    pid = client.post("/api/v1/projects", json={"name": "Phase10 Analytics"}, headers=hdr).json()["id"]

    st = client.get(f"/api/v1/projects/{pid}/analytics/status", headers=hdr)
    assert st.status_code == 200
    assert st.json()["enable_live_eval"] is False
    assert st.json()["enable_live_judge"] is False

    rc = client.post(
        f"/api/v1/projects/{pid}/rate-cards",
        json={
            "provider": "groq",
            "model_id": "example-model-id",
            "input_price_per_million": "0.50",
            "output_price_per_million": "1.00",
            "pricing_source": "Unit test placeholder (not live billing)",
            "verified_on": "2026-12-28",
        },
        headers=hdr,
    )
    assert rc.status_code == 201, rc.text

    # Attempting to bypass paid budget enforcement via is_live_paid=False must still be BLOCKED
    # when execution_mode defaults to PAID_LIVE and MAX_RUN_COST_USD=0.0.
    bp_bypass = client.post(
        f"/api/v1/projects/{pid}/budget-preview",
        json={
            "planned_cases": 3,
            "planned_judge_calls": 2,
            "estimated_input_tokens_per_call": 500,
            "estimated_output_tokens_per_call": 200,
            "rate_card_id": rc.json()["id"],
            "is_live_paid": False,
        },
        headers=hdr,
    )
    assert bp_bypass.status_code == 200
    assert bp_bypass.json()["allowed"] is False
    assert bp_bypass.json()["execution_mode"] == "PAID_LIVE"
    assert bp_bypass.json()["cost_status"] == "ESTIMATED"
    assert bp_bypass.json()["violations"]

    # OFFLINE_SIMULATION explicitly labels preview and admits within call/token bounds.
    bp_sim = client.post(
        f"/api/v1/projects/{pid}/budget-preview",
        json={
            "planned_cases": 3,
            "planned_judge_calls": 2,
            "estimated_input_tokens_per_call": 500,
            "estimated_output_tokens_per_call": 200,
            "rate_card_id": rc.json()["id"],
            "execution_mode": "OFFLINE_SIMULATION",
        },
        headers=hdr,
    )
    assert bp_sim.status_code == 200
    assert bp_sim.json()["allowed"] is True
    assert bp_sim.json()["is_simulation"] is True

    # Unknown pricing in PAID_LIVE must be BLOCKED.
    bp_unk = client.post(
        f"/api/v1/projects/{pid}/budget-preview",
        json={"planned_cases": 1, "planned_judge_calls": 0, "execution_mode": "PAID_LIVE"},
        headers=hdr,
    )
    assert bp_unk.status_code == 200
    assert bp_unk.json()["allowed"] is False
    assert bp_unk.json()["cost_status"] == "UNKNOWN_PRICING"

    # VERIFIED_FREE_QUOTA with a nonzero synthetic card must be BLOCKED.
    bp_free_bad = client.post(
        f"/api/v1/projects/{pid}/budget-preview",
        json={"planned_cases": 1, "rate_card_id": rc.json()["id"], "execution_mode": "VERIFIED_FREE_QUOTA"},
        headers=hdr,
    )
    assert bp_free_bad.status_code == 200
    assert bp_free_bad.json()["allowed"] is False

    # VERIFIED_PROVIDER requires verified_on date.
    rc_bad = client.post(
        f"/api/v1/projects/{pid}/rate-cards",
        json={
            "provider": "groq",
            "model_id": "free-model",
            "input_price_per_million": "0",
            "output_price_per_million": "0",
            "pricing_source": "Official pricing page",
            "verification_status": "VERIFIED_PROVIDER",
        },
        headers=hdr,
    )
    assert rc_bad.status_code == 422

    # VERIFIED_FREE_QUOTA with VERIFIED_PROVIDER $0/1M card is ADMITTED.
    rc_free = client.post(
        f"/api/v1/projects/{pid}/rate-cards",
        json={
            "provider": "groq",
            "model_id": "free-model",
            "input_price_per_million": "0",
            "output_price_per_million": "0",
            "pricing_source": "Synthetic verified zero-cost test card",
            "verification_status": "VERIFIED_PROVIDER",
            "verified_on": "2026-12-28",
        },
        headers=hdr,
    )
    assert rc_free.status_code == 201, rc_free.text
    bp_free_ok = client.post(
        f"/api/v1/projects/{pid}/budget-preview",
        json={"planned_cases": 1, "rate_card_id": rc_free.json()["id"], "execution_mode": "VERIFIED_FREE_QUOTA"},
        headers=hdr,
    )
    assert bp_free_ok.status_code == 200
    assert bp_free_ok.json()["allowed"] is True

    usage = client.get(f"/api/v1/projects/{pid}/analytics/usage", headers=hdr)
    assert usage.status_code == 200
    assert usage.json()["estimated_cost_usd"] is None


def test_live_model_api_worker_usage_persistence_and_gating(
    client: TestClient, sqlite_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.worker import EvaluationWorker
    from sqlalchemy.orm import sessionmaker

    client.post("/api/v1/auth/register", json={"email": "p10w@example.com", "password": "StrongPassword!123", "display_name": "P10W"})
    tok = client.post("/api/v1/auth/login", json={"email": "p10w@example.com", "password": "StrongPassword!123"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    pid = client.post("/api/v1/projects", json={"name": "Phase10 Worker E2E"}, headers=hdr).json()["id"]

    tid = client.post(
        f"/api/v1/projects/{pid}/targets",
        json={"name": "Groq Test", "target_type": "MODEL_API", "adapter_key": "model_api_placeholder_v1"},
        headers=hdr,
    ).json()["id"]
    tv_id = client.post(
        f"/api/v1/targets/{tid}/versions",
        json={"version_label": "groq-v1", "model_id": "llama-3.1-8b-instant", "config_json": {"temperature": 0}},
        headers=hdr,
    ).json()["id"]
    did = client.post(f"/api/v1/projects/{pid}/datasets", json={"name": "DS"}, headers=hdr).json()["id"]
    jsonl = '{"case_key":"L1","category":"EXACT_MATCH","severity":"HIGH","input_json":{"question":"Say OK"},"expectation_json":{"expected_text":"OK"}}\n'
    dv_id = client.post(f"/api/v1/datasets/{did}/import", json={"format": "jsonl", "content": jsonl, "label": "v1"}, headers=hdr).json()["id"]
    ec_resp = client.post(
        f"/api/v1/projects/{pid}/evaluators",
        json={"name": "Eval10", "rules": [{"rule_id": "ex", "rule_type": "exact_match", "parameters": {}}]},
        headers=hdr,
    )
    assert ec_resp.status_code == 201, ec_resp.text
    ec_id = ec_resp.json()["id"]
    rc_resp = client.post(
        f"/api/v1/projects/{pid}/rate-cards",
        json={
            "provider": "groq",
            "model_id": "llama-3.1-8b-instant",
            "input_price_per_million": "0.50",
            "output_price_per_million": "1.00",
            "pricing_source": "Mocked test rate card",
            "verified_on": "2026-12-28",
        },
        headers=hdr,
    )
    assert rc_resp.status_code == 201, rc_resp.text
    rc_id = rc_resp.json()["id"]

    # 1. Blocked when ENABLE_LIVE_EVAL=false
    monkeypatch.setattr("app.services.run_service.get_settings", lambda: _settings(enabled=False))
    blocked = client.post(
        f"/api/v1/projects/{pid}/runs",
        json={"target_version_id": tv_id, "dataset_version_id": dv_id, "evaluator_config_id": ec_id, "mode": "LIVE_MODEL_API"},
        headers=hdr,
    )
    assert blocked.status_code == 400
    assert blocked.json()["error"]["code"] == "live_eval_disabled"

    # 2. Blocked when planned calls exceed MAX_LIVE_MODEL_CALLS (10 in _settings)
    monkeypatch.setattr("app.services.run_service.get_settings", lambda: _settings(enabled=True))
    over_budget = client.post(
        f"/api/v1/projects/{pid}/runs",
        json={"target_version_id": tv_id, "dataset_version_id": dv_id, "evaluator_config_id": ec_id, "mode": "LIVE_MODEL_API", "max_cases": 15},
        headers=hdr,
    )
    assert over_budget.status_code == 400
    assert over_budget.json()["error"]["code"] == "budget_exceeded"

    # 3. Allowed run executed end-to-end through real EvaluationWorker + mocked Groq transport
    queued = client.post(
        f"/api/v1/projects/{pid}/runs",
        json={
            "target_version_id": tv_id,
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "LIVE_MODEL_API",
            "max_cases": 1,
            "budget": {"max_cases": 1, "model_id": "llama-3.1-8b-instant", "rate_card_id": rc_id},
        },
        headers=hdr,
    )
    assert queued.status_code == 202, queued.text

    def _mock_groq(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-worker-001",
                "model": "llama-3.1-8b-instant",
                "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1000, "completion_tokens": 500, "total_tokens": 1500},
            },
        )

    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    worker = EvaluationWorker(
        factory,
        llm_transport=httpx.MockTransport(_mock_groq),
        settings_override=_settings(enabled=True),
    )
    assert worker.process_one_job() is True

    # Verify UsageRecord persisted and surfaced by analytics API
    usage = client.get(f"/api/v1/projects/{pid}/analytics/usage", headers=hdr).json()
    assert usage["usage_record_count"] == 1
    assert usage["total_input_tokens"] == 1000
    assert usage["total_output_tokens"] == 500
    assert usage["cost_status"] == "ESTIMATED"
    assert Decimal(usage["estimated_cost_usd"]) == Decimal("0.001")
    assert usage["by_role"]["TARGET"]["usage_record_count"] == 1


def test_usage_record_call_id_idempotency_and_role_aggregation(
    client: TestClient, sqlite_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.models.analytics import UsageRecord
    from app.models.run import CaseRun, Run
    from app.worker import EvaluationWorker
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import sessionmaker

    client.post("/api/v1/auth/register", json={"email": "p10u@example.com", "password": "StrongPassword!123", "display_name": "P10U"})
    tok = client.post("/api/v1/auth/login", json={"email": "p10u@example.com", "password": "StrongPassword!123"}).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    pid = client.post("/api/v1/projects", json={"name": "Phase10 Usage Idem"}, headers=hdr).json()["id"]

    tid = client.post(
        f"/api/v1/projects/{pid}/targets",
        json={"name": "Groq Test", "target_type": "MODEL_API", "adapter_key": "model_api_placeholder_v1"},
        headers=hdr,
    ).json()["id"]
    tv_id = client.post(
        f"/api/v1/targets/{tid}/versions",
        json={"version_label": "groq-v1", "model_id": "llama-3.1-8b-instant", "config_json": {"temperature": 0}},
        headers=hdr,
    ).json()["id"]
    did = client.post(f"/api/v1/projects/{pid}/datasets", json={"name": "DS"}, headers=hdr).json()["id"]
    jsonl = (
        '{"case_key":"U1","category":"EXACT_MATCH","severity":"HIGH","input_json":{"question":"Q1"},"expectation_json":{"expected_text":"OK"}}\n'
        '{"case_key":"U2","category":"EXACT_MATCH","severity":"HIGH","input_json":{"question":"Q2"},"expectation_json":{"expected_text":"OK"}}\n'
    )
    dv_id = client.post(f"/api/v1/datasets/{did}/import", json={"format": "jsonl", "content": jsonl, "label": "v1"}, headers=hdr).json()["id"]
    ec_id = client.post(
        f"/api/v1/projects/{pid}/evaluators",
        json={"name": "Eval10U", "rules": [{"rule_id": "ex", "rule_type": "exact_match", "parameters": {}}]},
        headers=hdr,
    ).json()["id"]
    rc_id = client.post(
        f"/api/v1/projects/{pid}/rate-cards",
        json={
            "provider": "groq",
            "model_id": "llama-3.1-8b-instant",
            "input_price_per_million": "1.00",
            "output_price_per_million": "2.00",
            "pricing_source": "Synthetic test card",
            "verification_status": "SYNTHETIC_TEST",
        },
        headers=hdr,
    ).json()["id"]

    # Zero paid budget must block LIVE_MODEL_API run creation when estimated cost > 0
    zero_budget_settings = _settings(enabled=True).model_copy(update={"MAX_RUN_COST_USD": 0.0})
    monkeypatch.setattr("app.services.run_service.get_settings", lambda: zero_budget_settings)
    blocked_zero = client.post(
        f"/api/v1/projects/{pid}/runs",
        json={
            "target_version_id": tv_id,
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "LIVE_MODEL_API",
            "max_cases": 1,
            "budget": {"max_cases": 1, "model_id": "llama-3.1-8b-instant", "rate_card_id": rc_id},
        },
        headers=hdr,
    )
    assert blocked_zero.status_code == 400
    assert blocked_zero.json()["error"]["code"] == "budget_exceeded"

    # Allow run creation with sufficient budget, then test worker pre-dispatch cap (1 call max)
    monkeypatch.setattr("app.services.run_service.get_settings", lambda: _settings(enabled=True))
    queued = client.post(
        f"/api/v1/projects/{pid}/runs",
        json={
            "target_version_id": tv_id,
            "dataset_version_id": dv_id,
            "evaluator_config_id": ec_id,
            "mode": "LIVE_MODEL_API",
            "max_cases": 2,
            "budget": {"max_cases": 2, "model_id": "llama-3.1-8b-instant", "rate_card_id": rc_id},
        },
        headers=hdr,
    )
    assert queued.status_code == 202, queued.text
    run_id = queued.json()["id"]

    calls_seen = 0

    def _mock_groq(_req: httpx.Request) -> httpx.Response:
        nonlocal calls_seen
        calls_seen += 1
        return httpx.Response(
            200,
            json={
                "id": f"chatcmpl-{calls_seen}",
                "model": "llama-3.1-8b-instant",
                "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300},
            },
        )

    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    capped_settings = _settings(enabled=True).model_copy(update={"MAX_LIVE_MODEL_CALLS": 1})
    worker = EvaluationWorker(factory, llm_transport=httpx.MockTransport(_mock_groq), settings_override=capped_settings)
    assert worker.process_one_job() is True
    assert calls_seen == 1  # Second case blocked before dispatch!

    with factory() as db:
        statuses = sorted(cr.status for cr in db.query(CaseRun).filter(CaseRun.run_id == run_id).all())
        assert "PROVIDER_BLOCKED" in statuses
        first_cr = db.query(CaseRun).filter(CaseRun.run_id == run_id).first()
        assert first_cr is not None

        # Distinct legitimate call_id (e.g., retry or second target call) succeeds
        db.add(
            UsageRecord(
                project_id=pid,
                run_id=run_id,
                case_run_id=first_cr.id,
                call_id="retry-target-call-2",
                role="TARGET",
                provider="groq",
                requested_model_id="llama-3.1-8b-instant",
                input_tokens=100,
                output_tokens=50,
                total_tokens=150,
                estimated_cost_usd=Decimal("0.00020000"),
                cost_status="ESTIMATED",
            )
        )
        # Legitimate JUDGE call on same case_run_id succeeds
        db.add(
            UsageRecord(
                project_id=pid,
                run_id=run_id,
                case_run_id=first_cr.id,
                call_id="judge-call-1",
                role="JUDGE",
                provider="groq",
                requested_model_id="llama-3.1-8b-instant",
                input_tokens=300,
                output_tokens=100,
                total_tokens=400,
                estimated_cost_usd=Decimal("0.00050000"),
                cost_status="ESTIMATED",
            )
        )
        db.commit()

        # Duplicate (run_id, call_id) must be rejected by DB unique constraint
        db.add(
            UsageRecord(
                project_id=pid,
                run_id=run_id,
                case_run_id=first_cr.id,
                call_id="judge-call-1",
                role="JUDGE",
                provider="groq",
                requested_model_id="llama-3.1-8b-instant",
                input_tokens=300,
                output_tokens=100,
                total_tokens=400,
                estimated_cost_usd=Decimal("0.00050000"),
                cost_status="ESTIMATED",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        assert db.get(Run, run_id) is not None

    usage = client.get(f"/api/v1/projects/{pid}/analytics/usage", headers=hdr).json()
    assert usage["usage_record_count"] == 3
    assert usage["by_role"]["TARGET"]["usage_record_count"] == 2
    assert usage["by_role"]["JUDGE"]["usage_record_count"] == 1
    assert usage["total_input_tokens"] == 600
    assert usage["total_output_tokens"] == 250
    assert Decimal(usage["estimated_cost_usd"]) == Decimal("0.0011")
