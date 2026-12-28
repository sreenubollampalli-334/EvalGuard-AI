"""Durable MySQL-backed evaluation worker orchestrating cases via LangGraph (Phase 4).

Run with:
    python -m app.worker

Responsibility boundary:
- MySQL (authoritative): job claim, worker lease/heartbeat fencing, attempt records,
  terminal case statuses, assertions, and persisted run_events.
- LangGraph + SQLite checkpointer (per-case orchestration): 7-node workflow state machine
  with minimal checkpoint references under CHECKPOINT_PATH. Completed cases are never
  re-executed, and interrupted attempts are marked INTERRUPTED conservatively.
"""

import logging
import signal
import socket
import time
from datetime import timedelta
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.base import AdapterContext, TargetAdapter
from app.adapters.finsight_adapter import FinSightLiveLocalAdapter, FinSightReplayAdapter
from app.adapters.fixture_adapter import FixtureAdapter
from app.adapters.llm_provider import GroqTargetAdapter
from app.adapters.refund_adapter import RefundAgentAdapter
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.database.base import utc_now
from app.database.session import create_db_engine, create_session_factory
from app.evaluators.base import CaseContext
from app.graph.checkpointer import open_sqlite_checkpointer
from app.graph.state import CaseGraphState, build_thread_id
from app.graph.workflow import CaseExecutionRuntime, build_case_graph
from app.models.analytics import ModelRateCard, UsageRecord
from app.models.dataset import TestCase
from app.models.evaluator import EvaluatorConfig
from app.models.run import (
    TERMINAL_CASE_STATUSES,
    AssertionResult,
    Attempt,
    CaseRun,
    CaseRunStatus,
    JobStatus,
    Run,
    RunJob,
    RunStatus,
)
from app.models.target import Target, TargetVersion
from app.repositories.run_repository import RunRepository
from app.services.analytics_engine import estimate_cost_usd

logger = logging.getLogger(__name__)


def _default_worker_id() -> str:
    return f"{socket.gethostname()}-{uuid4().hex[:8]}"


class EvaluationWorker:
    """Single-threaded durable worker delegating per-case orchestration to LangGraph."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *,
        checkpoint_path: str | None = None,
        worker_id: str | None = None,
        lease_seconds: int = 60,
        poll_interval: float = 0.5,
        llm_transport: Any = None,
        settings_override: Settings | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.checkpoint_path = checkpoint_path
        self.worker_id = worker_id or _default_worker_id()
        self.lease_seconds = lease_seconds
        self.poll_interval = poll_interval
        self._llm_transport = llm_transport
        self._settings_override = settings_override
        self._stop_requested = False

    def request_stop(self) -> None:
        self._stop_requested = True

    def _verify_lease(self, db: Session, job_id: str) -> RunJob | None:
        job = db.execute(
            select(RunJob).where(RunJob.id == job_id).with_for_update()
        ).scalar_one_or_none()
        if job is None or job.worker_id != self.worker_id or job.job_status != JobStatus.CLAIMED:
            return None
        return job

    def _is_run_cancelled(self, run_id: str) -> bool:
        with self.session_factory() as db:
            run = db.get(Run, run_id)
            return run is None or run.cancel_requested_at is not None

    def _emit_run_event(
        self,
        *,
        run_id: str,
        case_run_id: str | None,
        event_type: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        with self.session_factory() as db:
            RunRepository(db).add_event(
                run_id=run_id,
                case_run_id=case_run_id,
                event_type=event_type,
                payload=payload,
            )
            db.commit()

    def process_one_job(
        self,
        *,
        checkpointer: BaseCheckpointSaver | None = None,
    ) -> bool:
        """Attempt to claim and execute one queued/stale job. Returns True if a job was handled."""
        now = utc_now()
        lease_until = now + timedelta(seconds=self.lease_seconds)

        # 1. Claim job transactionally and release locks immediately.
        with self.session_factory() as db:
            repo = RunRepository(db)
            job = repo.claim_next_job(worker_id=self.worker_id, now=now, lease_until=lease_until)
            if job is None:
                return False
            job_id = job.id
            run_id = job.run_id
            run = db.get(Run, run_id)
            if run is None:
                job.job_status = JobStatus.FAILED
                db.commit()
                return True

            if run.status == RunStatus.QUEUED:
                run.status = RunStatus.RUNNING
                run.started_at = now
                repo.add_event(
                    run_id=run.id,
                    event_type="RUN_STARTED",
                    payload={"worker_id": self.worker_id},
                )
            else:
                # Conservative recovery: mark previously RUNNING cases INTERRUPTED (never replay).
                stale_cases = (
                    db.execute(
                        select(CaseRun).where(
                            CaseRun.run_id == run.id,
                            CaseRun.status == CaseRunStatus.RUNNING,
                        )
                    )
                    .scalars()
                    .all()
                )
                for cr in stale_cases:
                    cr.status = CaseRunStatus.INTERRUPTED
                    cr.completed_at = now
                    repo.add_event(
                        run_id=run.id,
                        case_run_id=cr.id,
                        event_type="CASE_INTERRUPTED",
                        payload={"reason": "Recovered from expired worker lease"},
                    )

            tv = db.get(TargetVersion, run.target_version_id)
            target = db.get(Target, tv.target_id) if tv else None
            ec = db.get(EvaluatorConfig, run.evaluator_config_id)
            run_mode = str(run.mode)
            fixture_key = str((run.budget_json or {}).get("fixture_key") or "phase3_default_v1")
            replay_key = str((run.budget_json or {}).get("replay_key") or "finsight_replay_baseline_v1")
            variant_key = str((run.budget_json or {}).get("variant_key") or "refund_baseline_v1")
            requested_model_id = (run.budget_json or {}).get("model_id") or (tv.model_id if tv else None)
            rate_card_id = (run.budget_json or {}).get("rate_card_id")
            project_id = run.project_id
            timeout_seconds = int((run.budget_json or {}).get("timeout_seconds") or 30)
            max_cases = int((run.budget_json or {}).get("max_cases") or 50)
            configured_rules = list((ec.config_json or {}).get("rules") or []) if ec else []
            target_type = str(target.target_type) if target else "UNKNOWN"
            adapter_key = str(target.adapter_key) if target else "unknown"
            version_label = str(tv.version_label) if tv else "unknown"
            target_version_id = run.target_version_id
            evaluator_config_id = run.evaluator_config_id

            pending_pairs = db.execute(
                select(CaseRun, TestCase)
                .join(TestCase, TestCase.id == CaseRun.test_case_id)
                .where(CaseRun.run_id == run.id, CaseRun.status == CaseRunStatus.PENDING)
                .order_by(TestCase.case_key.asc())
            ).all()
            pending_items = [
                (
                    cr.id,
                    tc.id,
                    CaseContext(
                        case_key=tc.case_key,
                        category=str(tc.category),
                        severity=str(tc.severity),
                        input_json=tc.input_json,
                        expectation_json=tc.expectation_json,
                    ),
                )
                for cr, tc in pending_pairs
            ]
            db.commit()

        active_settings = self._settings_override or get_settings()
        adapter: TargetAdapter
        if run_mode == "FINSIGHT_REPLAY":
            adapter = FinSightReplayAdapter(replay_key=replay_key)
        elif run_mode == "FINSIGHT_LIVE_LOCAL":
            adapter = FinSightLiveLocalAdapter(settings=active_settings)
        elif run_mode == "MOCK_AGENT_SANDBOX":
            adapter = RefundAgentAdapter(variant_key=variant_key)
        elif run_mode == "LIVE_MODEL_API":
            adapter = GroqTargetAdapter(
                settings=active_settings,
                model_id=str(requested_model_id) if requested_model_id else None,
                transport=self._llm_transport,
            )
        else:
            adapter = FixtureAdapter(fixture_key=fixture_key)
        budget_remaining = max_cases

        # 2. Orchestrate each pending case via LangGraph (outside DB row locks).
        for case_run_id, test_case_id, case_ctx in pending_items:
            if self._stop_requested:
                break

            with self.session_factory() as db:
                if self._verify_lease(db, job_id) is None:
                    logger.warning("Worker lost job lease", extra={"extra_fields": {"job_id": job_id}})
                    return True
                run = db.get(Run, run_id)
                if run is None or run.cancel_requested_at is not None:
                    break
                cr = db.get(CaseRun, case_run_id)
                if cr is None or CaseRunStatus(cr.status) in TERMINAL_CASE_STATUSES:
                    continue

                # Pre-dispatch shared budget enforcement for LIVE_MODEL_API runs (TARGET + JUDGE)
                if run_mode == "LIVE_MODEL_API":
                    from decimal import Decimal

                    used_rows = (
                        db.execute(select(UsageRecord).where(UsageRecord.run_id == run_id))
                        .scalars()
                        .all()
                    )
                    target_calls_used = sum(1 for r in used_rows if r.role == "TARGET")
                    spent_cost = sum(
                        (r.estimated_cost_usd for r in used_rows if r.estimated_cost_usd is not None),
                        Decimal("0"),
                    )
                    max_calls_limit = int(active_settings.MAX_LIVE_MODEL_CALLS)
                    max_cost_limit = Decimal(str(active_settings.MAX_RUN_COST_USD))
                    exec_mode = str((run.budget_json or {}).get("execution_mode") or "PAID_LIVE")
                    if target_calls_used >= max_calls_limit or (
                        exec_mode != "VERIFIED_FREE_QUOTA" and spent_cost > max_cost_limit
                    ):
                        cr.status = CaseRunStatus.PROVIDER_BLOCKED
                        cr.completed_at = utc_now()
                        RunRepository(db).add_event(
                            run_id=run_id,
                            case_run_id=case_run_id,
                            event_type="BUDGET_EXHAUSTED_BEFORE_DISPATCH",
                            payload={
                                "case_key": case_ctx.case_key,
                                "target_calls_used": target_calls_used,
                                "max_live_model_calls": max_calls_limit,
                                "spent_cost_usd": str(spent_cost),
                                "max_run_cost_usd": str(max_cost_limit),
                            },
                        )
                        db.commit()
                        continue

                attempt_started = utc_now()
                cr.status = CaseRunStatus.RUNNING
                cr.started_at = attempt_started
                attempt = Attempt(
                    case_run_id=cr.id,
                    attempt_number=1,
                    status="RUNNING",
                    started_at=attempt_started,
                )
                db.add(attempt)
                db.flush()
                attempt_id = attempt.id
                job = db.get(RunJob, job_id)
                if job is not None:
                    job.heartbeat_at = attempt_started
                    job.lease_expires_at = attempt_started + timedelta(seconds=self.lease_seconds)
                RunRepository(db).add_event(
                    run_id=run_id,
                    case_run_id=case_run_id,
                    event_type="CASE_STARTED",
                    payload={
                        "case_key": case_ctx.case_key,
                        "attempt_id": attempt_id,
                        "worker_id": self.worker_id,
                    },
                )
                db.commit()

            # Build per-attempt LangGraph runtime and unique thread_id.
            thread_id = build_thread_id(
                run_id=run_id,
                case_run_id=case_run_id,
                attempt_id=attempt_id,
            )
            buffered_events: list[tuple[str, dict[str, Any]]] = []

            def _emit(event_type: str, payload: dict[str, Any]) -> None:
                # Stream graph events immediately to MySQL so SSE sees live node progress.
                self._emit_run_event(
                    run_id=run_id,
                    case_run_id=case_run_id,
                    event_type=event_type,
                    payload=payload,
                )
                buffered_events.append((event_type, payload))

            runtime = CaseExecutionRuntime(
                adapter=adapter,
                adapter_context=AdapterContext(
                    run_id=run_id,
                    case_run_id=case_run_id,
                    case_key=case_ctx.case_key,
                    target_type=target_type,
                    adapter_key=adapter_key,
                    version_label=version_label,
                    timeout_seconds=timeout_seconds,
                    fixture_key=fixture_key,
                ),
                case_context=case_ctx,
                configured_rules=configured_rules,
                emit_event=_emit,
                is_cancelled=lambda: self._is_run_cancelled(run_id),
            )

            initial_state: CaseGraphState = {
                "run_id": run_id,
                "case_run_id": case_run_id,
                "test_case_id": test_case_id,
                "target_version_id": target_version_id,
                "evaluator_config_id": evaluator_config_id,
                "attempt_id": attempt_id,
                "attempt_number": 1,
                "worker_id": self.worker_id,
                "normalized_result_reference": None,
                "assertion_result_references": [],
                "execution_stage": "init",
                "execution_status": "RUNNING",
                "error_code": None,
                "cancellation_requested": False,
                "budget_remaining": budget_remaining,
                "target_status": "ok",
                "retry_permitted": False,
            }

            compiled = build_case_graph(runtime, checkpointer=checkpointer)
            config = {"configurable": {"thread_id": thread_id}}
            final_state = compiled.invoke(initial_state, config=config)
            budget_remaining = int(final_state.get("budget_remaining", budget_remaining))

            if checkpointer is not None:
                self._emit_run_event(
                    run_id=run_id,
                    case_run_id=case_run_id,
                    event_type="CHECKPOINT_SAVED",
                    payload={"thread_id": thread_id, "stage": final_state["execution_stage"]},
                )

            final_status = CaseRunStatus(runtime.final_status)
            finished = utc_now()
            normalized = runtime.normalized_result

            # 3. Fence commit with lease verification & terminal immutability guard.
            with self.session_factory() as db:
                if self._verify_lease(db, job_id) is None:
                    logger.warning(
                        "Discarding result: worker lost job lease",
                        extra={"extra_fields": {"job_id": job_id, "case_run_id": case_run_id}},
                    )
                    return True
                cr = db.get(CaseRun, case_run_id)
                if cr is None or CaseRunStatus(cr.status) in TERMINAL_CASE_STATUSES:
                    continue

                attempt = db.get(Attempt, attempt_id)
                if attempt is not None:
                    attempt.status = final_status.value
                    if normalized is not None:
                        attempt.sanitized_output = (
                            normalized.output
                            if isinstance(normalized.output, dict)
                            else {"value": normalized.output, "raw_output": normalized.raw_output}
                        )
                        attempt.sanitized_trace = [
                            ev.model_dump(mode="json") for ev in normalized.tool_events
                        ]
                        attempt.error_code = normalized.error_code or final_state.get("error_code")
                        attempt.latency_ms = normalized.elapsed_ms
                        attempt.usage_json = normalized.usage
                    else:
                        attempt.error_code = final_state.get("error_code")
                    attempt.completed_at = finished

                for assertion in runtime.assertions:
                    db.add(
                        AssertionResult(
                            case_run_id=cr.id,
                            attempt_id=attempt_id,
                            rule_key=assertion.rule_key,
                            rule_type=assertion.rule_type,
                            severity=assertion.severity,
                            verdict=assertion.verdict.value,
                            expected_json=assertion.expected,
                            observed_json=assertion.observed,
                            evidence_reference=assertion.evidence_reference,
                            reason=assertion.reason,
                        )
                    )
                cr.status = final_status
                cr.final_attempt_id = attempt_id
                cr.completed_at = finished

                # Phase 10: Persist idempotent UsageRecord keyed by (run_id, call_id)
                if run_mode == "LIVE_MODEL_API" and normalized is not None:
                    call_id = f"{attempt_id}:target:1"
                    existing_usage = db.execute(
                        select(UsageRecord).where(
                            UsageRecord.run_id == run_id, UsageRecord.call_id == call_id
                        )
                    ).scalar_one_or_none()
                    if existing_usage is None:
                        usage_dict = normalized.usage or {}
                        in_tok = usage_dict.get("input_tokens")
                        out_tok = usage_dict.get("output_tokens")
                        tot_tok = usage_dict.get("total_tokens")
                        in_p = None
                        out_p = None
                        rc_id = None
                        if rate_card_id:
                            rc = db.get(ModelRateCard, str(rate_card_id))
                            if rc is not None and rc.project_id == project_id:
                                rc_id = rc.id
                                in_p = rc.input_price_per_million
                                out_p = rc.output_price_per_million
                        est_cost, cost_status = estimate_cost_usd(
                            input_tokens=in_tok,
                            output_tokens=out_tok,
                            input_price_per_million=in_p,
                            output_price_per_million=out_p,
                        )
                        db.add(
                            UsageRecord(
                                project_id=project_id,
                                run_id=run_id,
                                case_run_id=cr.id,
                                attempt_id=attempt_id,
                                call_id=call_id,
                                role="TARGET",
                                provider="groq",
                                requested_model_id=str(
                                    normalized.evidence_metadata.get("requested_model_id")
                                    or requested_model_id
                                    or "unknown"
                                ),
                                returned_model_id=normalized.model_id,
                                input_tokens=in_tok,
                                output_tokens=out_tok,
                                total_tokens=tot_tok,
                                latency_ms=normalized.elapsed_ms,
                                estimated_cost_usd=est_cost,
                                cost_status=cost_status,
                                rate_card_id=rc_id,
                                provider_request_id=normalized.evidence_metadata.get("provider_request_id"),
                                error_code=normalized.error_code,
                            )
                        )

                RunRepository(db).add_event(
                    run_id=run_id,
                    case_run_id=cr.id,
                    event_type="CASE_COMPLETED",
                    payload={
                        "case_key": case_ctx.case_key,
                        "status": final_status.value,
                        "attempt_id": attempt_id,
                        "thread_id": thread_id,
                        "stage_timings_ms": runtime.stage_timings_ms,
                    },
                )
                db.commit()

        # 4. Finalize run & job if lease is still owned.
        with self.session_factory() as db:
            job = self._verify_lease(db, job_id)
            if job is None:
                return True
            run = db.get(Run, run_id)
            if run is None:
                job.job_status = JobStatus.FAILED
                db.commit()
                return True

            done_at = utc_now()
            repo = RunRepository(db)
            if run.cancel_requested_at is not None:
                pending = (
                    db.execute(
                        select(CaseRun).where(
                            CaseRun.run_id == run.id, CaseRun.status == CaseRunStatus.PENDING
                        )
                    )
                    .scalars()
                    .all()
                )
                for cr in pending:
                    cr.status = CaseRunStatus.CANCELLED
                    cr.completed_at = done_at
                run.status = RunStatus.CANCELLED
                run.completed_at = done_at
                job.job_status = JobStatus.CANCELLED
                repo.add_event(run_id=run.id, event_type="RUN_CANCELLED")
            elif not self._stop_requested:
                run.status = RunStatus.COMPLETED
                run.completed_at = done_at
                job.job_status = JobStatus.COMPLETED
                repo.add_event(run_id=run.id, event_type="RUN_COMPLETED")
            else:
                job.job_status = JobStatus.QUEUED
                job.worker_id = None
                job.lease_expires_at = None
            db.commit()

        return True

    def run_forever(self) -> None:
        settings = get_settings()
        ckpt_path = self.checkpoint_path or settings.CHECKPOINT_PATH
        logger.info("Worker started", extra={"extra_fields": {"worker_id": self.worker_id}})
        with open_sqlite_checkpointer(ckpt_path) as checkpointer:
            while not self._stop_requested:
                try:
                    worked = self.process_one_job(checkpointer=checkpointer)
                except Exception as exc:
                    logger.error(
                        "Worker iteration failed",
                        extra={"extra_fields": {"error_type": type(exc).__name__}},
                    )
                    worked = False
                if not worked and not self._stop_requested:
                    time.sleep(self.poll_interval)
        logger.info("Worker stopped", extra={"extra_fields": {"worker_id": self.worker_id}})


def main() -> None:
    settings = get_settings()
    configure_logging("INFO")
    engine = create_db_engine(settings)
    factory = create_session_factory(engine)
    worker = EvaluationWorker(factory, checkpoint_path=settings.CHECKPOINT_PATH)

    def _handle_signal(_sig, _frame) -> None:
        worker.request_stop()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)
    try:
        worker.run_forever()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
