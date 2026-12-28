"""Evaluation Run, CaseRun, Assertion, Event, SSE Stream, and Worker Health API routes."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.database.base import ensure_utc, utc_now
from app.models.run import CaseRunStatus, JobStatus, Run, RunJob, RunStatus
from app.models.user import User
from app.repositories.run_repository import RunRepository
from app.schemas.common import PaginatedResponse
from app.schemas.run import (
    AssertionResultResponse,
    CaseRunDetailResponse,
    CaseRunResponse,
    RunCreateRequest,
    RunEventResponse,
    RunResponse,
)
from app.services.run_service import EvaluationRunService, build_summary_metrics

router = APIRouter(tags=["runs"])


@router.post(
    "/projects/{project_id}/runs",
    response_model=RunResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_run(
    project_id: str,
    payload: RunCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunResponse:
    return EvaluationRunService(db).create_run(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/runs",
    response_model=PaginatedResponse[RunResponse],
)
def list_runs(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RunResponse]:
    items, total = EvaluationRunService(db).list_runs(
        project_id=project_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/runs/{run_id}", response_model=RunResponse)
def get_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunResponse:
    return EvaluationRunService(db).get_run(run_id=run_id, actor=current_user)


@router.get(
    "/runs/{run_id}/cases",
    response_model=PaginatedResponse[CaseRunResponse],
)
def list_run_cases(
    run_id: str,
    case_status: CaseRunStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CaseRunResponse]:
    items, total = EvaluationRunService(db).list_case_runs(
        run_id=run_id, actor=current_user, status=case_status, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/case-runs/{case_run_id}", response_model=CaseRunDetailResponse)
def get_case_run_detail(
    case_run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CaseRunDetailResponse:
    return EvaluationRunService(db).get_case_run_detail(
        case_run_id=case_run_id, actor=current_user
    )


@router.get(
    "/case-runs/{case_run_id}/assertions",
    response_model=list[AssertionResultResponse],
)
def list_case_assertions(
    case_run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AssertionResultResponse]:
    return EvaluationRunService(db).list_assertions(case_run_id=case_run_id, actor=current_user)


@router.get("/runs/{run_id}/events", response_model=list[RunEventResponse])
def list_run_events(
    run_id: str,
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RunEventResponse]:
    return EvaluationRunService(db).list_events(
        run_id=run_id, actor=current_user, after_id=after_id, limit=limit
    )


@router.post("/runs/{run_id}/cancel", response_model=RunResponse)
def cancel_run(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RunResponse:
    return EvaluationRunService(db).cancel_run(run_id=run_id, actor=current_user)


@router.get("/runs/{run_id}/worker-health")
def get_worker_health(
    run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return bounded, authorized worker and execution health for a run."""
    svc = EvaluationRunService(db)
    run_resp = svc.get_run(run_id=run_id, actor=current_user)
    job = db.execute(select(RunJob).where(RunJob.run_id == run_id)).scalar_one_or_none()
    now = utc_now()

    worker_state = "unavailable"
    last_heartbeat = None
    job_status = None
    if job is not None:
        job_status = str(job.job_status)
        hb = ensure_utc(job.heartbeat_at)
        lease = ensure_utc(job.lease_expires_at)
        last_heartbeat = hb.astimezone(UTC).isoformat() if hb else None
        if job.job_status == JobStatus.QUEUED:
            worker_state = "idle"
        elif job.job_status == JobStatus.CLAIMED:
            if lease is not None and lease <= now:
                worker_state = "stale"
            else:
                worker_state = "running"
        else:
            worker_state = "completed"

    events = RunRepository(db).list_events(run_id=run_id, after_id=0, limit=500)
    active_stage = None
    for ev in reversed(events):
        if ev.sanitized_payload and ev.sanitized_payload.get("stage"):
            active_stage = ev.sanitized_payload["stage"]
            break

    s = run_resp.summary
    return {
        "run_id": run_id,
        "run_status": run_resp.status.value,
        "job_status": job_status,
        "worker_state": worker_state,
        "last_heartbeat": last_heartbeat,
        "active_stage": active_stage,
        "completed_cases": (
            (s.passed_cases + s.failed_cases + s.review_required_cases + s.interrupted_cases + s.cancelled_cases)
            if s
            else 0
        ),
        "pending_cases": s.pending_cases if s else 0,
        "interrupted_cases": s.interrupted_cases if s else 0,
    }


@router.get("/runs/{run_id}/stream")
async def stream_run_events(
    run_id: str,
    request: Request,
    after_id: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Authenticated Server-Sent Events stream replaying authoritative MySQL run_events.

    Does NOT hold DB sessions or transactions open during idle waits.
    """
    session_factory = request.app.state.session_factory
    # Authorize up front before opening the streaming response.
    with session_factory() as db:
        EvaluationRunService(db).get_run(run_id=run_id, actor=current_user)

    cursor = after_id
    if last_event_id is not None:
        try:
            cursor = max(cursor, int(last_event_id.strip()))
        except ValueError:
            pass

    async def event_generator() -> AsyncIterator[str]:
        nonlocal cursor
        heartbeat_counter = 0
        terminal_statuses = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}

        while True:
            if await request.is_disconnected():
                break

            with session_factory() as db:
                repo = RunRepository(db)
                events = repo.list_events(run_id=run_id, after_id=cursor, limit=100)
                run = db.get(Run, run_id)
                run_status = RunStatus(run.status) if run else RunStatus.FAILED
                counts = repo.compute_run_summary_counts(run_id) if run else None

            if events:
                heartbeat_counter = 0
                for ev in events:
                    cursor = ev.id
                    payload = {
                        "id": ev.id,
                        "run_id": ev.run_id,
                        "case_run_id": ev.case_run_id,
                        "event_type": ev.event_type,
                        "sanitized_payload": ev.sanitized_payload,
                        "created_at": ev.created_at.isoformat() if ev.created_at else None,
                    }
                    yield (
                        f"id: {ev.id}\n"
                        f"event: run_event\n"
                        f"data: {json.dumps(payload)}\n\n"
                    )
            else:
                heartbeat_counter += 1
                if heartbeat_counter >= 6:
                    heartbeat_counter = 0
                    hb_payload = {
                        "run_id": run_id,
                        "run_status": run_status.value,
                        "cursor": cursor,
                    }
                    yield f"event: heartbeat\ndata: {json.dumps(hb_payload)}\n\n"

            if run_status in terminal_statuses and not events:
                summary_payload = {
                    "run_id": run_id,
                    "run_status": run_status.value,
                    "summary": build_summary_metrics(counts).model_dump() if counts else None,
                }
                yield f"event: terminal\ndata: {json.dumps(summary_payload)}\n\n"
                break

            await asyncio.sleep(0.5)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
