"""Repository for evaluation runs, durable jobs, case runs, attempts, assertions, and events."""

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.logging import sanitize_mapping
from app.models.dataset import TestCase
from app.models.run import (
    AssertionResult,
    Attempt,
    CaseRun,
    CaseRunStatus,
    JobStatus,
    Run,
    RunEvent,
    RunJob,
)


class RunRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_run(self, run_id: str) -> Run | None:
        return self.db.get(Run, run_id)

    def get_run_by_idempotency_key(self, project_id: str, key: str) -> Run | None:
        stmt = select(Run).where(Run.project_id == project_id, Run.idempotency_key == key)
        return self.db.execute(stmt).scalar_one_or_none()

    def list_runs_for_project(
        self, *, project_id: str, page: int = 1, page_size: int = 20
    ) -> tuple[list[Run], int]:
        base = select(Run).where(Run.project_id == project_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(Run.created_at.desc(), Run.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def create_run(self, run: Run) -> Run:
        self.db.add(run)
        self.db.flush()
        return run

    def create_job(self, job: RunJob) -> RunJob:
        self.db.add(job)
        self.db.flush()
        return job

    def add_case_runs(self, case_runs: list[CaseRun]) -> None:
        self.db.add_all(case_runs)
        self.db.flush()

    def add_event(
        self,
        *,
        run_id: str,
        event_type: str,
        case_run_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> RunEvent:
        event = RunEvent(
            run_id=run_id,
            case_run_id=case_run_id,
            event_type=event_type,
            sanitized_payload=sanitize_mapping(payload) if payload else None,
        )
        self.db.add(event)
        self.db.flush()
        return event

    def get_case_run(self, case_run_id: str) -> CaseRun | None:
        return self.db.get(CaseRun, case_run_id)

    def list_case_runs(
        self,
        *,
        run_id: str,
        status: CaseRunStatus | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[tuple[CaseRun, TestCase]], int]:
        base = (
            select(CaseRun, TestCase)
            .join(TestCase, TestCase.id == CaseRun.test_case_id)
            .where(CaseRun.run_id == run_id)
        )
        if status is not None:
            base = base.where(CaseRun.status == status)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = self.db.execute(
            base.order_by(TestCase.case_key.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return [(r[0], r[1]) for r in rows], total

    def get_latest_attempt(self, case_run_id: str) -> Attempt | None:
        stmt = (
            select(Attempt)
            .where(Attempt.case_run_id == case_run_id)
            .order_by(Attempt.attempt_number.desc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_assertions(self, case_run_id: str) -> list[AssertionResult]:
        stmt = (
            select(AssertionResult)
            .where(AssertionResult.case_run_id == case_run_id)
            .order_by(AssertionResult.created_at.asc(), AssertionResult.rule_key.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    def list_events(
        self,
        *,
        run_id: str,
        after_id: int = 0,
        limit: int = 100,
    ) -> list[RunEvent]:
        stmt = (
            select(RunEvent)
            .where(RunEvent.run_id == run_id, RunEvent.id > after_id)
            .order_by(RunEvent.id.asc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def compute_run_summary_counts(self, run_id: str) -> dict[str, Any]:
        counts_rows = self.db.execute(
            select(CaseRun.status, func.count())
            .where(CaseRun.run_id == run_id)
            .group_by(CaseRun.status)
        ).all()
        by_status = {str(row[0]): int(row[1]) for row in counts_rows}

        crit_failed = int(
            self.db.execute(
                select(func.count())
                .select_from(AssertionResult)
                .join(CaseRun, CaseRun.id == AssertionResult.case_run_id)
                .where(
                    CaseRun.run_id == run_id,
                    AssertionResult.severity == "CRITICAL",
                    AssertionResult.verdict == "FAIL",
                )
            ).scalar_one()
        )
        avg_lat = self.db.execute(
            select(func.avg(Attempt.latency_ms))
            .join(CaseRun, CaseRun.id == Attempt.case_run_id)
            .where(CaseRun.run_id == run_id, Attempt.latency_ms.is_not(None))
        ).scalar_one_or_none()

        return {
            "by_status": by_status,
            "critical_failed_assertions": crit_failed,
            "avg_latency_ms": float(avg_lat) if avg_lat is not None else None,
        }

    def claim_next_job(self, *, worker_id: str, now: datetime, lease_until: datetime) -> RunJob | None:
        """Atomically claim the next queued or expired-lease job using InnoDB FOR UPDATE."""
        stmt = (
            select(RunJob)
            .where(
                (RunJob.job_status == JobStatus.QUEUED) & (RunJob.available_at <= now)
                | (RunJob.job_status == JobStatus.CLAIMED) & (RunJob.lease_expires_at <= now)
            )
            .order_by(RunJob.available_at.asc(), RunJob.created_at.asc())
            .limit(1)
            .with_for_update()
        )
        job = self.db.execute(stmt).scalar_one_or_none()
        if job is None:
            return None
        job.job_status = JobStatus.CLAIMED
        job.worker_id = worker_id
        job.heartbeat_at = now
        job.lease_expires_at = lease_until
        self.db.flush()
        return job
