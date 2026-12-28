"""EvaluationRunService: creation, idempotency, summary metrics, queries, and cancellation."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.finsight_adapter import (
    resolve_finsight_replay_file,
    validate_loopback_base_url,
)
from app.adapters.fixture_adapter import resolve_fixture_file
from app.adapters.refund_adapter import validate_refund_variant_key
from app.core.canonical import sha256_canonical
from app.core.config import get_settings
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.database.base import utc_now
from app.models.analytics import ModelRateCard
from app.models.dataset import Dataset, DatasetVersion, TestCase
from app.models.evaluator import EvaluatorConfig
from app.models.project_member import ProjectRole
from app.models.run import CaseRun, CaseRunStatus, JobStatus, Run, RunJob, RunStatus
from app.models.target import Target, TargetType, TargetVersion
from app.models.user import User
from app.repositories.run_repository import RunRepository
from app.schemas.run import (
    AssertionResultResponse,
    AttemptResponse,
    CaseRunDetailResponse,
    CaseRunResponse,
    RunCreateRequest,
    RunEventResponse,
    RunResponse,
    RunSummaryMetrics,
)
from app.services.analytics_engine import check_budget_admission, estimate_cost_usd
from app.services.audit_service import AuditService
from app.services.comparison_engine import attribute_failure
from app.services.project_service import ProjectService

WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}


def build_summary_metrics(counts: dict[str, Any]) -> RunSummaryMetrics:
    by = counts["by_status"]
    pending = by.get(CaseRunStatus.PENDING.value, 0)
    running = by.get(CaseRunStatus.RUNNING.value, 0)
    passed = by.get(CaseRunStatus.PASSED.value, 0)
    failed = by.get(CaseRunStatus.FAILED.value, 0)
    review_req = by.get(CaseRunStatus.REVIEW_REQUIRED.value, 0)
    interrupted = by.get(CaseRunStatus.INTERRUPTED.value, 0)
    blocked = by.get(CaseRunStatus.PROVIDER_BLOCKED.value, 0)
    skipped = by.get(CaseRunStatus.SKIPPED.value, 0)
    cancelled = by.get(CaseRunStatus.CANCELLED.value, 0)

    total = pending + running + passed + failed + review_req + interrupted + blocked + skipped + cancelled
    decided = passed + failed
    evaluated = passed + failed + review_req

    coverage = round(evaluated / total, 4) if total > 0 else None
    decided_pass_rate = round(passed / decided, 4) if decided > 0 else None
    overall_pass_rate = round(passed / total, 4) if total > 0 else None
    avg_lat = round(counts["avg_latency_ms"], 2) if counts["avg_latency_ms"] is not None else None

    return RunSummaryMetrics(
        total_cases=total,
        pending_cases=pending,
        running_cases=running,
        passed_cases=passed,
        failed_cases=failed,
        review_required_cases=review_req,
        interrupted_cases=interrupted,
        provider_blocked_cases=blocked,
        skipped_cases=skipped,
        cancelled_cases=cancelled,
        critical_failed_assertions=counts["critical_failed_assertions"],
        evaluation_coverage=coverage,
        decided_case_pass_rate=decided_pass_rate,
        overall_pass_rate=overall_pass_rate,
        avg_latency_ms=avg_lat,
    )


class EvaluationRunService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.runs = RunRepository(db)
        self.projects = ProjectService(db)
        self.audit = AuditService(db)

    def _to_run_response(self, run: Run) -> RunResponse:
        counts = self.runs.compute_run_summary_counts(run.id)
        return RunResponse(
            id=run.id,
            project_id=run.project_id,
            target_version_id=run.target_version_id,
            dataset_version_id=run.dataset_version_id,
            evaluator_config_id=run.evaluator_config_id,
            mode=run.mode,
            status=RunStatus(run.status),
            target_config_hash=run.target_config_hash,
            dataset_sha256=run.dataset_sha256,
            evaluator_sha256=run.evaluator_sha256,
            idempotency_key=run.idempotency_key,
            budget_json=run.budget_json,
            created_by=run.created_by,
            created_at=run.created_at,
            started_at=run.started_at,
            completed_at=run.completed_at,
            cancel_requested_at=run.cancel_requested_at,
            summary=build_summary_metrics(counts),
        )

    def create_run(
        self, *, project_id: str, actor: User, payload: RunCreateRequest
    ) -> RunResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot start runs.", code="project_archived")

        # Validate execution mode configuration safely (no arbitrary paths, no unapproved URLs).
        settings = get_settings()
        replay_key: str | None = None
        variant_key: str | None = None
        if payload.mode == "OFFLINE_FIXTURE":
            resolve_fixture_file(payload.budget.fixture_key)
        elif payload.mode == "FINSIGHT_REPLAY":
            replay_key = payload.budget.replay_key or "finsight_replay_baseline_v1"
            resolve_finsight_replay_file(replay_key)
        elif payload.mode == "FINSIGHT_LIVE_LOCAL":
            if not settings.ENABLE_FINSIGHT_LIVE:
                raise BadRequestError(
                    "FinSight live local integration is disabled (ENABLE_FINSIGHT_LIVE=false).",
                    code="finsight_live_disabled",
                )
            validate_loopback_base_url(settings.FINSIGHT_BASE_URL)
        elif payload.mode == "MOCK_AGENT_SANDBOX":
            variant_key = payload.budget.variant_key or "refund_baseline_v1"
            validate_refund_variant_key(variant_key)
        elif payload.mode == "LIVE_MODEL_API":
            if not settings.ENABLE_LIVE_EVAL:
                raise BadRequestError(
                    "Live model evaluation is disabled by default (ENABLE_LIVE_EVAL=false).",
                    code="live_eval_disabled",
                )
            if not settings.GROQ_API_KEY:
                raise BadRequestError(
                    "GROQ_API_KEY is not configured in ignored .env.",
                    code="provider_credentials_missing",
                )
            planned = payload.max_cases or payload.budget.max_cases
            planned_judge = payload.budget.planned_judge_calls
            in_price: Decimal | None = None
            out_price: Decimal | None = None
            rate_card_verified_zero = False
            if payload.budget.rate_card_id:
                rc = self.db.get(ModelRateCard, payload.budget.rate_card_id)
                if rc is None or rc.project_id != project_id:
                    raise NotFoundError("Rate card not found.", code="rate_card_not_found")
                in_price = rc.input_price_per_million
                out_price = rc.output_price_per_million
                rate_card_verified_zero = (
                    rc.verification_status == "VERIFIED_PROVIDER"
                    and in_price == Decimal("0")
                    and out_price == Decimal("0")
                )
            total_calls = planned + planned_judge
            est_in = total_calls * 400
            est_out = total_calls * 200
            est_cost, _ = estimate_cost_usd(
                input_tokens=est_in,
                output_tokens=est_out,
                input_price_per_million=in_price,
                output_price_per_million=out_price,
            )
            cost_mode = (
                "VERIFIED_FREE_QUOTA"
                if payload.budget.execution_mode == "VERIFIED_FREE_QUOTA"
                else "PAID_LIVE"
            )
            free_quota_verified = cost_mode == "VERIFIED_FREE_QUOTA" and rate_card_verified_zero
            allowed, violations = check_budget_admission(
                planned_cases=planned,
                max_model_calls=int(settings.MAX_LIVE_MODEL_CALLS),
                planned_judge_calls=planned_judge,
                max_judge_calls=20,
                estimated_input_tokens=est_in,
                max_input_tokens=50000,
                estimated_output_tokens=est_out,
                max_output_tokens=10000,
                estimated_cost_usd=est_cost,
                max_run_cost_usd=Decimal(str(settings.MAX_RUN_COST_USD)),
                execution_mode=cost_mode,
                free_quota_verified=free_quota_verified,
            )
            if not allowed:
                raise BadRequestError(
                    "Live evaluation run blocked by budget admission: " + "; ".join(violations),
                    code="budget_exceeded",
                )

        max_cases = payload.max_cases or payload.budget.max_cases
        fingerprint = sha256_canonical(
            {
                "project_id": project_id,
                "target_version_id": payload.target_version_id,
                "dataset_version_id": payload.dataset_version_id,
                "evaluator_config_id": payload.evaluator_config_id,
                "mode": payload.mode,
                "max_cases": max_cases,
                "fixture_key": payload.budget.fixture_key,
                "replay_key": replay_key,
                "variant_key": variant_key,
            }
        )

        # Idempotency check before creating new work.
        if payload.idempotency_key:
            existing = self.runs.get_run_by_idempotency_key(project_id, payload.idempotency_key)
            if existing is not None:
                if existing.request_fingerprint != fingerprint:
                    raise ConflictError(
                        "Idempotency key was already used with a different run configuration.",
                        code="idempotency_conflict",
                    )
                return self._to_run_response(existing)

        # Validate target version belongs to project and is FIXTURE + active.
        tv = self.db.get(TargetVersion, payload.target_version_id)
        if tv is None:
            raise NotFoundError("Target version not found.", code="target_version_not_found")
        target = self.db.get(Target, tv.target_id)
        if target is None or target.project_id != project_id:
            raise NotFoundError("Target version not found.", code="target_version_not_found")
        if target.archived_at is not None:
            raise ConflictError("Archived targets cannot be evaluated.", code="target_archived")
        if not target.enabled:
            raise ConflictError("Disabled targets cannot be evaluated.", code="target_disabled")
        actual_type = TargetType(target.target_type)
        if payload.mode == "OFFLINE_FIXTURE" and actual_type != TargetType.FIXTURE:
            raise BadRequestError(
                f"Target type '{target.target_type}' is not executable in OFFLINE_FIXTURE mode. "
                "Select a FIXTURE target or use FINSIGHT_REPLAY / FINSIGHT_LIVE_LOCAL for FINSIGHT targets.",
                code="unsupported_target_type",
            )
        if payload.mode in {"FINSIGHT_REPLAY", "FINSIGHT_LIVE_LOCAL"} and actual_type != TargetType.FINSIGHT:
            raise BadRequestError(
                f"Mode '{payload.mode}' requires a FINSIGHT target, got '{target.target_type}'.",
                code="unsupported_target_type",
            )
        if payload.mode == "MOCK_AGENT_SANDBOX" and actual_type != TargetType.MOCK_AGENT:
            raise BadRequestError(
                f"Mode 'MOCK_AGENT_SANDBOX' requires a MOCK_AGENT target, got '{target.target_type}'.",
                code="unsupported_target_type",
            )
        if payload.mode == "LIVE_MODEL_API" and actual_type != TargetType.MODEL_API:
            raise BadRequestError(
                f"Mode 'LIVE_MODEL_API' requires a MODEL_API target, got '{target.target_type}'.",
                code="unsupported_target_type",
            )

        # Validate dataset version belongs to project and dataset is not archived.
        dv = self.db.get(DatasetVersion, payload.dataset_version_id)
        if dv is None:
            raise NotFoundError("Dataset version not found.", code="dataset_version_not_found")
        ds = self.db.get(Dataset, dv.dataset_id)
        if ds is None or ds.project_id != project_id:
            raise NotFoundError("Dataset version not found.", code="dataset_version_not_found")
        if ds.archived_at is not None:
            raise ConflictError("Archived datasets cannot be evaluated.", code="dataset_archived")

        # Validate evaluator config belongs to project.
        ec = self.db.get(EvaluatorConfig, payload.evaluator_config_id)
        if ec is None or ec.project_id != project_id:
            raise NotFoundError("Evaluator config not found.", code="evaluator_config_not_found")

        cases = (
            self.db.execute(
                select(TestCase)
                .where(TestCase.dataset_version_id == dv.id)
                .order_by(TestCase.case_key.asc())
                .limit(max_cases)
            )
            .scalars()
            .all()
        )
        if not cases:
            raise BadRequestError("Dataset snapshot contains no test cases.", code="empty_dataset")

        budget_dict = payload.budget.model_dump(mode="json")
        budget_dict["max_cases"] = max_cases
        if replay_key is not None:
            budget_dict["replay_key"] = replay_key
        else:
            budget_dict.pop("replay_key", None)
        if variant_key is not None:
            budget_dict["variant_key"] = variant_key
        else:
            budget_dict.pop("variant_key", None)

        try:
            run = self.runs.create_run(
                Run(
                    project_id=project_id,
                    target_version_id=tv.id,
                    dataset_version_id=dv.id,
                    evaluator_config_id=ec.id,
                    mode=payload.mode,
                    status=RunStatus.QUEUED,
                    target_config_hash=tv.config_hash,
                    dataset_sha256=dv.sha256,
                    evaluator_sha256=ec.sha256,
                    idempotency_key=payload.idempotency_key,
                    request_fingerprint=fingerprint,
                    budget_json=budget_dict,
                    created_by=actor.id,
                )
            )
            self.runs.create_job(RunJob(run_id=run.id, job_status=JobStatus.QUEUED))
            self.runs.add_case_runs(
                [
                    CaseRun(
                        run_id=run.id,
                        test_case_id=tc.id,
                        status=CaseRunStatus.PENDING,
                    )
                    for tc in cases
                ]
            )
            self.runs.add_event(
                run_id=run.id,
                event_type="run.queued",
                payload={"planned_cases": len(cases), "mode": payload.mode},
            )
            self.audit.record(
                action="run.created",
                resource_type="run",
                resource_id=run.id,
                actor_id=actor.id,
                project_id=project_id,
                metadata={
                    "mode": payload.mode,
                    "planned_cases": len(cases),
                    "dataset_sha256": dv.sha256,
                },
            )
            self.db.commit()
            self.db.refresh(run)
            return self._to_run_response(run)
        except IntegrityError as exc:
            self.db.rollback()
            if payload.idempotency_key:
                existing = self.runs.get_run_by_idempotency_key(project_id, payload.idempotency_key)
                if existing is not None and existing.request_fingerprint == fingerprint:
                    return self._to_run_response(existing)
            raise ConflictError("Could not create run due to conflict.", code="run_conflict") from exc

    def _require_run(
        self, *, run_id: str, actor: User, allowed_roles: set[ProjectRole] | None = None
    ) -> Run:
        run = self.runs.get_run(run_id)
        if run is None:
            raise NotFoundError("Run not found.", code="run_not_found")
        self.projects.require_membership(
            project_id=run.project_id, actor=actor, allowed_roles=allowed_roles
        )
        return run

    def list_runs(
        self, *, project_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[RunResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        rows, total = self.runs.list_runs_for_project(
            project_id=project_id, page=page, page_size=page_size
        )
        return [self._to_run_response(r) for r in rows], total

    def get_run(self, *, run_id: str, actor: User) -> RunResponse:
        run = self._require_run(run_id=run_id, actor=actor)
        return self._to_run_response(run)

    def list_case_runs(
        self,
        *,
        run_id: str,
        actor: User,
        status: CaseRunStatus | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[CaseRunResponse], int]:
        self._require_run(run_id=run_id, actor=actor)
        rows, total = self.runs.list_case_runs(
            run_id=run_id, status=status, page=page, page_size=page_size
        )
        items = [
            CaseRunResponse(
                id=cr.id,
                run_id=cr.run_id,
                test_case_id=cr.test_case_id,
                case_key=tc.case_key,
                category=str(tc.category),
                severity=str(tc.severity),
                status=CaseRunStatus(cr.status),
                final_attempt_id=cr.final_attempt_id,
                started_at=cr.started_at,
                completed_at=cr.completed_at,
            )
            for cr, tc in rows
        ]
        return items, total

    def get_case_run_detail(self, *, case_run_id: str, actor: User) -> CaseRunDetailResponse:
        cr = self.runs.get_case_run(case_run_id)
        if cr is None:
            raise NotFoundError("Case run not found.", code="case_run_not_found")
        self._require_run(run_id=cr.run_id, actor=actor)
        tc = self.db.get(TestCase, cr.test_case_id)
        assert tc is not None
        latest = self.runs.get_latest_attempt(cr.id)
        assertions = self.runs.list_assertions(cr.id)
        assertion_dicts = [
            {
                "rule_key": a.rule_key,
                "rule_type": a.rule_type,
                "severity": a.severity,
                "verdict": a.verdict,
                "evidence_reference": a.evidence_reference,
                "reason": a.reason,
            }
            for a in assertions
        ]
        rca = attribute_failure(assertion_dicts, latest.error_code if latest else None)
        return CaseRunDetailResponse(
            id=cr.id,
            run_id=cr.run_id,
            test_case_id=cr.test_case_id,
            case_key=tc.case_key,
            category=str(tc.category),
            severity=str(tc.severity),
            status=CaseRunStatus(cr.status),
            final_attempt_id=cr.final_attempt_id,
            started_at=cr.started_at,
            completed_at=cr.completed_at,
            input_json=tc.input_json,
            expectation_json=tc.expectation_json,
            latest_attempt=AttemptResponse.model_validate(latest) if latest else None,
            assertions=[AssertionResultResponse.model_validate(a) for a in assertions],
            root_cause_findings=rca,
        )

    def list_assertions(
        self, *, case_run_id: str, actor: User
    ) -> list[AssertionResultResponse]:
        cr = self.runs.get_case_run(case_run_id)
        if cr is None:
            raise NotFoundError("Case run not found.", code="case_run_not_found")
        self._require_run(run_id=cr.run_id, actor=actor)
        return [AssertionResultResponse.model_validate(a) for a in self.runs.list_assertions(cr.id)]

    def list_events(
        self, *, run_id: str, actor: User, after_id: int = 0, limit: int = 100
    ) -> list[RunEventResponse]:
        self._require_run(run_id=run_id, actor=actor)
        return [
            RunEventResponse.model_validate(e)
            for e in self.runs.list_events(run_id=run_id, after_id=after_id, limit=limit)
        ]

    def cancel_run(self, *, run_id: str, actor: User) -> RunResponse:
        run = self._require_run(run_id=run_id, actor=actor, allowed_roles=WRITE_ROLES)
        if RunStatus(run.status) in {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}:
            return self._to_run_response(run)

        now = utc_now()
        run.cancel_requested_at = now
        if RunStatus(run.status) == RunStatus.QUEUED:
            run.status = RunStatus.CANCELLED
            run.completed_at = now
            if run.job is not None:
                run.job.job_status = JobStatus.CANCELLED
            pending_cases = (
                self.db.execute(
                    select(CaseRun).where(
                        CaseRun.run_id == run.id, CaseRun.status == CaseRunStatus.PENDING
                    )
                )
                .scalars()
                .all()
            )
            for cr in pending_cases:
                cr.status = CaseRunStatus.CANCELLED
                cr.completed_at = now
        self.runs.add_event(run_id=run.id, event_type="run.cancel_requested")
        self.audit.record(
            action="run.cancel_requested",
            resource_type="run",
            resource_id=run.id,
            actor_id=actor.id,
            project_id=run.project_id,
        )
        self.db.commit()
        self.db.refresh(run)
        return self._to_run_response(run)
