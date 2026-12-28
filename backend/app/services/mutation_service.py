"""Phase 8 MutationService & ConsistencyService reusing EvaluationRunService and durable worker."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.canonical import sha256_canonical
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.database.base import utc_now
from app.models.dataset import Dataset, DatasetVersion, TestCase
from app.models.evaluator import EvaluatorConfig
from app.models.mutation import (
    CampaignStatus,
    MutantOutcome,
    MutationCampaign,
    MutationCampaignMember,
    MutationResult,
    MutationSpec,
    RepeatGroup,
    RepeatGroupMember,
)
from app.models.project_member import ProjectRole
from app.models.run import AssertionResult, Attempt, CaseRun, Run, RunStatus
from app.models.target import Target, TargetVersion
from app.models.user import User
from app.mutations.engine import (
    classify_mutant,
    compute_consistency_metrics,
    compute_mutation_metrics,
)
from app.schemas.mutation import (
    MutationCampaignCreateRequest,
    MutationCampaignResponse,
    MutationExcludeRequest,
    MutationResultResponse,
    MutationSpecCreateRequest,
    MutationSpecResponse,
    RepeatGroupCreateRequest,
    RepeatGroupResponse,
)
from app.schemas.run import RunBudgetSchema, RunCreateRequest
from app.services.audit_service import AuditService
from app.services.project_service import ProjectService
from app.services.run_service import EvaluationRunService

WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}
REVIEW_ROLES = {ProjectRole.OWNER, ProjectRole.REVIEWER}
FINISHED_RUN_STATUSES = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}


class MutationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.projects = ProjectService(db)
        self.audit = AuditService(db)
        self.runs = EvaluationRunService(db)

    # --- Mutation Specs ---

    def create_spec(
        self, *, project_id: str, actor: User, payload: MutationSpecCreateRequest
    ) -> MutationSpecResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot create mutations.", code="project_archived")

        target = self.db.get(Target, payload.target_id)
        if target is None or target.project_id != project_id:
            raise NotFoundError("Target not found.", code="target_not_found")

        cfg_hash = sha256_canonical(
            {
                "target_id": payload.target_id,
                "mutation_key": payload.mutation_key,
                "mutation_category": payload.mutation_category.value,
                "severity": payload.severity,
                "applicable_case_keys": sorted(payload.applicable_case_keys),
                "controlled_variant_key": payload.controlled_variant_key,
                "is_control": payload.is_control,
            }
        )
        spec = MutationSpec(
            project_id=project_id,
            target_id=payload.target_id,
            mutation_key=payload.mutation_key.strip(),
            name=payload.name.strip(),
            description=payload.description,
            mutation_category=payload.mutation_category,
            severity=payload.severity,
            applicable_case_keys=sorted(set(payload.applicable_case_keys)),
            controlled_variant_key=payload.controlled_variant_key.strip(),
            is_control=payload.is_control,
            configuration_hash=cfg_hash,
            created_by=actor.id,
        )
        self.db.add(spec)
        try:
            self.db.flush()
            self.audit.record(
                action="mutation_spec.created",
                resource_type="mutation_spec",
                resource_id=spec.id,
                actor_id=actor.id,
                project_id=project_id,
                metadata={"mutation_key": spec.mutation_key, "category": payload.mutation_category.value},
            )
            self.db.commit()
            self.db.refresh(spec)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Mutation key already exists in project.", code="mutation_key_exists") from exc
        return MutationSpecResponse.model_validate(spec)

    def list_specs(
        self, *, project_id: str, actor: User, page: int = 1, page_size: int = 50
    ) -> tuple[list[MutationSpecResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        base = select(MutationSpec).where(MutationSpec.project_id == project_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(MutationSpec.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [MutationSpecResponse.model_validate(r) for r in rows], total

    def get_spec(self, *, mutation_id: str, actor: User) -> MutationSpecResponse:
        spec = self.db.get(MutationSpec, mutation_id)
        if spec is None:
            raise NotFoundError("Mutation spec not found.", code="mutation_not_found")
        self.projects.require_membership(project_id=spec.project_id, actor=actor)
        return MutationSpecResponse.model_validate(spec)

    # --- Helpers for loading run verdicts ---

    def _run_case_statuses(self, run_id: str) -> tuple[dict[str, str], dict[str, str | None]]:
        rows = self.db.execute(
            select(CaseRun, TestCase)
            .join(TestCase, TestCase.id == CaseRun.test_case_id)
            .where(CaseRun.run_id == run_id)
        ).all()
        by_case: dict[str, str] = {}
        err_codes: dict[str, str | None] = {}
        for cr, tc in rows:
            by_case[tc.case_key] = str(cr.status)
            if cr.final_attempt_id:
                att = self.db.get(Attempt, cr.final_attempt_id)
                err_codes[tc.case_key] = att.error_code if att else None
        return by_case, err_codes

    def _build_budget(self, mode: str, key: str | None, max_cases: int) -> RunBudgetSchema:
        if mode == "FINSIGHT_REPLAY":
            return RunBudgetSchema(max_cases=max_cases, replay_key=key or "finsight_replay_baseline_v1")
        if mode == "MOCK_AGENT_SANDBOX":
            return RunBudgetSchema(max_cases=max_cases, variant_key=key or "refund_baseline_v1")
        return RunBudgetSchema(max_cases=max_cases, fixture_key=key or "phase3_default_v1")

    # --- Mutation Campaigns ---

    def create_campaign(
        self, *, project_id: str, actor: User, payload: MutationCampaignCreateRequest
    ) -> MutationCampaignResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot run campaigns.", code="project_archived")

        if len(payload.mutation_spec_ids) > payload.max_mutants:
            raise BadRequestError("Selected mutations exceed max_mutants budget.", code="budget_exceeded")

        tv = self.db.get(TargetVersion, payload.baseline_target_version_id)
        if tv is None:
            raise NotFoundError("Baseline target version not found.", code="target_version_not_found")
        target = self.db.get(Target, tv.target_id)
        if target is None or target.project_id != project_id:
            raise NotFoundError("Baseline target version not found.", code="target_version_not_found")

        dv = self.db.get(DatasetVersion, payload.dataset_version_id)
        if dv is None:
            raise NotFoundError("Dataset version not found.", code="dataset_version_not_found")
        ds = self.db.get(Dataset, dv.dataset_id)
        if ds is None or ds.project_id != project_id:
            raise NotFoundError("Dataset version not found.", code="dataset_version_not_found")

        ec = self.db.get(EvaluatorConfig, payload.evaluator_config_id)
        if ec is None or ec.project_id != project_id:
            raise NotFoundError("Evaluator config not found.", code="evaluator_config_not_found")

        specs: list[MutationSpec] = []
        for sid in dict.fromkeys(payload.mutation_spec_ids):
            sp = self.db.get(MutationSpec, sid)
            if sp is None or sp.project_id != project_id:
                raise NotFoundError(f"Mutation spec '{sid}' not found.", code="mutation_not_found")
            if sp.target_id != target.id:
                raise BadRequestError(
                    f"Mutation spec '{sp.mutation_key}' does not match baseline target.",
                    code="incompatible_target",
                )
            specs.append(sp)

        est_cases = dv.case_count * (1 + len(specs))
        if est_cases > payload.max_case_executions:
            raise BadRequestError(
                f"Campaign requires {est_cases} case executions, exceeding limit {payload.max_case_executions}.",
                code="budget_exceeded",
            )

        cfg_hash = sha256_canonical(
            {
                "baseline_target_version_id": tv.id,
                "dataset_version_id": dv.id,
                "evaluator_config_id": ec.id,
                "mode": payload.mode,
                "mutation_spec_ids": sorted(s.id for s in specs),
                "baseline_variant_key": payload.baseline_variant_key,
            }
        )

        camp = MutationCampaign(
            project_id=project_id,
            baseline_target_version_id=tv.id,
            dataset_version_id=dv.id,
            evaluator_config_id=ec.id,
            release_policy_id=payload.release_policy_id,
            mode=payload.mode,
            status=CampaignStatus.QUEUED,
            max_mutants=payload.max_mutants,
            max_case_executions=payload.max_case_executions,
            config_snapshot_json={
                "baseline_variant_key": payload.baseline_variant_key,
                "mutation_keys": [s.mutation_key for s in specs],
            },
            config_hash=cfg_hash,
            created_by=actor.id,
        )
        self.db.add(camp)
        self.db.flush()

        # Queue baseline run using existing durable EvaluationRunService (deterministic idempotency key)
        base_run = self.runs.create_run(
            project_id=project_id,
            actor=actor,
            payload=RunCreateRequest(
                target_version_id=tv.id,
                dataset_version_id=dv.id,
                evaluator_config_id=ec.id,
                mode=payload.mode,  # type: ignore[arg-type]
                max_cases=dv.case_count,
                budget=self._build_budget(payload.mode, payload.baseline_variant_key, dv.case_count),
                idempotency_key=f"mutcmp-base-{camp.id}"[:128],
            ),
        )
        camp.baseline_run_id = base_run.id

        # Queue mutant runs using deterministic idempotency keys
        for sp in specs:
            idem = f"mutcmp-{camp.id[:12]}-{sp.id[:12]}"
            m_run = self.runs.create_run(
                project_id=project_id,
                actor=actor,
                payload=RunCreateRequest(
                    target_version_id=tv.id,
                    dataset_version_id=dv.id,
                    evaluator_config_id=ec.id,
                    mode=payload.mode,  # type: ignore[arg-type]
                    max_cases=dv.case_count,
                    budget=self._build_budget(payload.mode, sp.controlled_variant_key, dv.case_count),
                    idempotency_key=idem,
                ),
            )
            self.db.add(
                MutationCampaignMember(
                    campaign_id=camp.id,
                    mutation_spec_id=sp.id,
                    run_id=m_run.id,
                    idempotency_key=idem,
                    status="QUEUED",
                )
            )

        self.audit.record(
            action="mutation_campaign.created",
            resource_type="mutation_campaign",
            resource_id=camp.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={"mode": payload.mode, "mutant_count": len(specs), "estimated_cases": est_cases},
        )
        self.db.commit()
        return self.get_campaign(campaign_id=camp.id, actor=actor)

    def _reconcile_campaign(self, camp: MutationCampaign) -> list[MutationResultResponse]:
        """Reconstruct campaign status and compute immutable MutationResult rows from finished runs."""
        members = (
            self.db.execute(
                select(MutationCampaignMember).where(MutationCampaignMember.campaign_id == camp.id)
            )
            .scalars()
            .all()
        )
        base_run = self.db.get(Run, camp.baseline_run_id) if camp.baseline_run_id else None
        base_finished = base_run is not None and RunStatus(base_run.status) in FINISHED_RUN_STATUSES
        base_map, _ = self._run_case_statuses(base_run.id) if base_finished and base_run else ({}, {})

        any_active = not base_finished
        changed = False
        results_out: list[MutationResultResponse] = []

        for mem in members:
            sp = self.db.get(MutationSpec, mem.mutation_spec_id)
            if sp is None:
                continue
            m_run = self.db.get(Run, mem.run_id) if mem.run_id else None
            m_finished = m_run is not None and RunStatus(m_run.status) in FINISHED_RUN_STATUSES
            if not m_finished:
                any_active = True
            elif mem.status != "COMPLETED":
                mem.status = "COMPLETED"
                changed = True

            existing = self.db.execute(
                select(MutationResult).where(
                    MutationResult.campaign_id == camp.id,
                    MutationResult.mutation_spec_id == sp.id,
                )
            ).scalar_one_or_none()

            if existing is None and base_finished and m_finished and base_run and m_run:
                mut_map, mut_errs = self._run_case_statuses(m_run.id)
                outcome, reason, ev = classify_mutant(
                    baseline_by_case=base_map,
                    mutant_by_case=mut_map,
                    applicable_case_keys=list(sp.applicable_case_keys or []),
                    mutant_error_codes=mut_errs,
                    is_control=bool(sp.is_control),
                )
                existing = MutationResult(
                    campaign_id=camp.id,
                    mutation_spec_id=sp.id,
                    member_id=mem.id,
                    baseline_run_id=base_run.id,
                    mutant_run_id=m_run.id,
                    outcome=outcome,
                    reason=reason,
                    evidence_json=ev,
                )
                self.db.add(existing)
                self.db.flush()
                changed = True

            if existing is not None:
                results_out.append(
                    MutationResultResponse(
                        id=existing.id,
                        campaign_id=existing.campaign_id,
                        mutation_spec_id=existing.mutation_spec_id,
                        mutation_key=sp.mutation_key,
                        name=sp.name,
                        mutation_category=str(sp.mutation_category),
                        severity=sp.severity,
                        controlled_variant_key=sp.controlled_variant_key,
                        is_control=bool(sp.is_control),
                        baseline_run_id=existing.baseline_run_id,
                        mutant_run_id=existing.mutant_run_id,
                        outcome=MutantOutcome(existing.outcome),
                        reason=existing.reason,
                        evidence_json=existing.evidence_json,
                        excluded_by=existing.excluded_by,
                        exclusion_reason=existing.exclusion_reason,
                        created_at=existing.created_at,
                    )
                )

        if camp.cancel_requested_at is not None or camp.status == CampaignStatus.CANCELLED:
            if camp.status != CampaignStatus.CANCELLED:
                camp.status = CampaignStatus.CANCELLED
                camp.completed_at = utc_now()
                changed = True
        elif not any_active and camp.status != CampaignStatus.COMPLETED:
            camp.status = CampaignStatus.COMPLETED
            camp.completed_at = utc_now()
            changed = True
        elif any_active and camp.status == CampaignStatus.QUEUED and base_run and RunStatus(base_run.status) == RunStatus.RUNNING:
            camp.status = CampaignStatus.RUNNING
            changed = True

        if changed:
            self.db.commit()
        return results_out

    def _campaign_response(
        self, camp: MutationCampaign, results: list[MutationResultResponse]
    ) -> MutationCampaignResponse:
        metrics = compute_mutation_metrics(
            [
                {
                    "outcome": r.outcome.value,
                    "mutation_category": r.mutation_category,
                    "severity": r.severity,
                    "is_control": r.is_control,
                }
                for r in results
            ]
        )
        return MutationCampaignResponse(
            id=camp.id,
            project_id=camp.project_id,
            baseline_target_version_id=camp.baseline_target_version_id,
            dataset_version_id=camp.dataset_version_id,
            evaluator_config_id=camp.evaluator_config_id,
            release_policy_id=camp.release_policy_id,
            baseline_run_id=camp.baseline_run_id,
            mode=camp.mode,
            status=CampaignStatus(camp.status),
            max_mutants=camp.max_mutants,
            max_case_executions=camp.max_case_executions,
            config_hash=camp.config_hash,
            created_by=camp.created_by,
            created_at=camp.created_at,
            completed_at=camp.completed_at,
            cancel_requested_at=camp.cancel_requested_at,
            metrics=metrics,
        )

    def list_campaigns(
        self, *, project_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[MutationCampaignResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        base = select(MutationCampaign).where(MutationCampaign.project_id == project_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(MutationCampaign.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        items = [self._campaign_response(c, self._reconcile_campaign(c)) for c in rows]
        return items, total

    def get_campaign(self, *, campaign_id: str, actor: User) -> MutationCampaignResponse:
        camp = self.db.get(MutationCampaign, campaign_id)
        if camp is None:
            raise NotFoundError("Mutation campaign not found.", code="campaign_not_found")
        self.projects.require_membership(project_id=camp.project_id, actor=actor)
        results = self._reconcile_campaign(camp)
        return self._campaign_response(camp, results)

    def get_campaign_results(
        self, *, campaign_id: str, actor: User
    ) -> list[MutationResultResponse]:
        camp = self.db.get(MutationCampaign, campaign_id)
        if camp is None:
            raise NotFoundError("Mutation campaign not found.", code="campaign_not_found")
        self.projects.require_membership(project_id=camp.project_id, actor=actor)
        return self._reconcile_campaign(camp)

    def cancel_campaign(self, *, campaign_id: str, actor: User) -> MutationCampaignResponse:
        camp = self.db.get(MutationCampaign, campaign_id)
        if camp is None:
            raise NotFoundError("Mutation campaign not found.", code="campaign_not_found")
        self.projects.require_membership(
            project_id=camp.project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        now = utc_now()
        camp.cancel_requested_at = now
        camp.status = CampaignStatus.CANCELLED
        camp.completed_at = now
        if camp.baseline_run_id:
            self.runs.cancel_run(run_id=camp.baseline_run_id, actor=actor)
        members = (
            self.db.execute(
                select(MutationCampaignMember).where(MutationCampaignMember.campaign_id == camp.id)
            )
            .scalars()
            .all()
        )
        for mem in members:
            if mem.run_id:
                self.runs.cancel_run(run_id=mem.run_id, actor=actor)
        self.audit.record(
            action="mutation_campaign.cancelled",
            resource_type="mutation_campaign",
            resource_id=camp.id,
            actor_id=actor.id,
            project_id=camp.project_id,
        )
        self.db.commit()
        return self.get_campaign(campaign_id=camp.id, actor=actor)

    def exclude_equivalent_mutant(
        self, *, result_id: str, actor: User, payload: MutationExcludeRequest
    ) -> MutationResultResponse:
        res = self.db.get(MutationResult, result_id)
        if res is None:
            raise NotFoundError("Mutation result not found.", code="mutation_result_not_found")
        camp = self.db.get(MutationCampaign, res.campaign_id)
        assert camp is not None
        self.projects.require_membership(
            project_id=camp.project_id, actor=actor, allowed_roles=REVIEW_ROLES
        )
        if MutantOutcome(res.outcome) != MutantOutcome.SURVIVED:
            raise BadRequestError(
                "Only SURVIVED mutants may be proposed for equivalent-mutant exclusion.",
                code="invalid_exclusion_target",
            )
        res.outcome = MutantOutcome.EQUIVALENT
        res.excluded_by = actor.id
        res.exclusion_reason = f"{payload.reason} (evidence: {payload.evidence_reference})"
        ev = dict(res.evidence_json or {})
        ev["equivalent_exclusion_evidence"] = payload.evidence_reference
        res.evidence_json = ev
        self.audit.record(
            action="mutation_result.excluded_equivalent",
            resource_type="mutation_result",
            resource_id=res.id,
            actor_id=actor.id,
            project_id=camp.project_id,
            metadata={"evidence_reference": payload.evidence_reference},
        )
        self.db.commit()
        sp = self.db.get(MutationSpec, res.mutation_spec_id)
        assert sp is not None
        return MutationResultResponse(
            id=res.id,
            campaign_id=res.campaign_id,
            mutation_spec_id=res.mutation_spec_id,
            mutation_key=sp.mutation_key,
            name=sp.name,
            mutation_category=str(sp.mutation_category),
            severity=sp.severity,
            controlled_variant_key=sp.controlled_variant_key,
            is_control=bool(sp.is_control),
            baseline_run_id=res.baseline_run_id,
            mutant_run_id=res.mutant_run_id,
            outcome=MutantOutcome(res.outcome),
            reason=res.reason,
            evidence_json=res.evidence_json,
            excluded_by=res.excluded_by,
            exclusion_reason=res.exclusion_reason,
            created_at=res.created_at,
        )

    # --- Repeat Groups (Consistency Testing) ---

    def create_repeat_group(
        self, *, project_id: str, actor: User, payload: RepeatGroupCreateRequest
    ) -> RepeatGroupResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot run repeat groups.", code="project_archived")

        tv = self.db.get(TargetVersion, payload.target_version_id)
        if tv is None:
            raise NotFoundError("Target version not found.", code="target_version_not_found")
        target = self.db.get(Target, tv.target_id)
        if target is None or target.project_id != project_id:
            raise NotFoundError("Target version not found.", code="target_version_not_found")

        dv = self.db.get(DatasetVersion, payload.dataset_version_id)
        if dv is None:
            raise NotFoundError("Dataset version not found.", code="dataset_version_not_found")
        ds = self.db.get(Dataset, dv.dataset_id)
        if ds is None or ds.project_id != project_id:
            raise NotFoundError("Dataset version not found.", code="dataset_version_not_found")

        ec = self.db.get(EvaluatorConfig, payload.evaluator_config_id)
        if ec is None or ec.project_id != project_id:
            raise NotFoundError("Evaluator config not found.", code="evaluator_config_not_found")

        key_val = (
            payload.replay_key
            if payload.mode == "FINSIGHT_REPLAY"
            else payload.variant_key
            if payload.mode == "MOCK_AGENT_SANDBOX"
            else payload.fixture_key
        )
        cfg_hash = sha256_canonical(
            {
                "target_version_id": tv.id,
                "dataset_version_id": dv.id,
                "evaluator_config_id": ec.id,
                "mode": payload.mode,
                "repetition_count": payload.repetition_count,
                "key": key_val,
            }
        )
        grp = RepeatGroup(
            project_id=project_id,
            target_version_id=tv.id,
            dataset_version_id=dv.id,
            evaluator_config_id=ec.id,
            mode=payload.mode,
            status=CampaignStatus.QUEUED,
            repetition_count=payload.repetition_count,
            case_scope_json=payload.case_scope,
            budget_json={"key": key_val, "max_cases": payload.max_cases},
            config_hash=cfg_hash,
            created_by=actor.id,
        )
        self.db.add(grp)
        self.db.flush()

        for idx in range(1, payload.repetition_count + 1):
            idem = f"rpt-{grp.id[:12]}-{idx}"
            run = self.runs.create_run(
                project_id=project_id,
                actor=actor,
                payload=RunCreateRequest(
                    target_version_id=tv.id,
                    dataset_version_id=dv.id,
                    evaluator_config_id=ec.id,
                    mode=payload.mode,  # type: ignore[arg-type]
                    max_cases=payload.max_cases,
                    budget=self._build_budget(payload.mode, key_val, payload.max_cases),
                    idempotency_key=idem,
                ),
            )
            self.db.add(
                RepeatGroupMember(
                    repeat_group_id=grp.id,
                    repetition_index=idx,
                    run_id=run.id,
                    idempotency_key=idem,
                )
            )
        self.audit.record(
            action="repeat_group.created",
            resource_type="repeat_group",
            resource_id=grp.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={"mode": payload.mode, "repetition_count": payload.repetition_count},
        )
        self.db.commit()
        return self.get_repeat_group(group_id=grp.id, actor=actor)

    def _reconcile_group_status(self, grp: RepeatGroup) -> list[RepeatGroupMember]:
        members = (
            self.db.execute(
                select(RepeatGroupMember)
                .where(RepeatGroupMember.repeat_group_id == grp.id)
                .order_by(RepeatGroupMember.repetition_index.asc())
            )
            .scalars()
            .all()
        )
        all_done = all(
            (r := self.db.get(Run, m.run_id)) is not None
            and RunStatus(r.status) in FINISHED_RUN_STATUSES
            for m in members
        )
        if grp.cancel_requested_at is not None or grp.status == CampaignStatus.CANCELLED:
            if grp.status != CampaignStatus.CANCELLED:
                grp.status = CampaignStatus.CANCELLED
                grp.completed_at = utc_now()
                self.db.commit()
        elif all_done and grp.status != CampaignStatus.COMPLETED:
            grp.status = CampaignStatus.COMPLETED
            grp.completed_at = utc_now()
            self.db.commit()
        return list(members)

    def list_repeat_groups(
        self, *, project_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[RepeatGroupResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        base = select(RepeatGroup).where(RepeatGroup.project_id == project_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(RepeatGroup.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        items = []
        for grp in rows:
            members = self._reconcile_group_status(grp)
            items.append(
                RepeatGroupResponse(
                    id=grp.id,
                    project_id=grp.project_id,
                    target_version_id=grp.target_version_id,
                    dataset_version_id=grp.dataset_version_id,
                    evaluator_config_id=grp.evaluator_config_id,
                    mode=grp.mode,
                    status=CampaignStatus(grp.status),
                    repetition_count=grp.repetition_count,
                    case_scope_json=grp.case_scope_json,
                    config_hash=grp.config_hash,
                    member_run_ids=[m.run_id for m in members],
                    created_by=grp.created_by,
                    created_at=grp.created_at,
                    completed_at=grp.completed_at,
                    cancel_requested_at=grp.cancel_requested_at,
                )
            )
        return items, total

    def get_repeat_group(self, *, group_id: str, actor: User) -> RepeatGroupResponse:
        grp = self.db.get(RepeatGroup, group_id)
        if grp is None:
            raise NotFoundError("Repeat group not found.", code="repeat_group_not_found")
        self.projects.require_membership(project_id=grp.project_id, actor=actor)
        members = self._reconcile_group_status(grp)
        return RepeatGroupResponse(
            id=grp.id,
            project_id=grp.project_id,
            target_version_id=grp.target_version_id,
            dataset_version_id=grp.dataset_version_id,
            evaluator_config_id=grp.evaluator_config_id,
            mode=grp.mode,
            status=CampaignStatus(grp.status),
            repetition_count=grp.repetition_count,
            case_scope_json=grp.case_scope_json,
            config_hash=grp.config_hash,
            member_run_ids=[m.run_id for m in members],
            created_by=grp.created_by,
            created_at=grp.created_at,
            completed_at=grp.completed_at,
            cancel_requested_at=grp.cancel_requested_at,
        )

    def get_repeat_group_results(self, *, group_id: str, actor: User) -> list[dict[str, Any]]:
        grp = self.db.get(RepeatGroup, group_id)
        if grp is None:
            raise NotFoundError("Repeat group not found.", code="repeat_group_not_found")
        self.projects.require_membership(project_id=grp.project_id, actor=actor)
        members = self._reconcile_group_status(grp)
        scope = set(grp.case_scope_json) if grp.case_scope_json else None

        obs_by_case: dict[str, list[dict[str, Any]]] = {}
        for m in members:
            rows = self.db.execute(
                select(CaseRun, TestCase)
                .join(TestCase, TestCase.id == CaseRun.test_case_id)
                .where(CaseRun.run_id == m.run_id)
            ).all()
            for cr, tc in rows:
                if scope and tc.case_key not in scope:
                    continue
                att = self.db.get(Attempt, cr.final_attempt_id) if cr.final_attempt_id else None
                crit_fails = int(
                    self.db.execute(
                        select(func.count(AssertionResult.id)).where(
                            AssertionResult.case_run_id == cr.id,
                            AssertionResult.severity == "CRITICAL",
                            AssertionResult.verdict == "FAIL",
                        )
                    ).scalar_one()
                )
                tool_names = (
                    [str(ev.get("tool_name", "")) for ev in (att.sanitized_trace or [])]
                    if att and att.sanitized_trace
                    else None
                )
                num_val = None
                if att and isinstance(att.sanitized_output, dict):
                    num_val = att.sanitized_output.get("value") or att.sanitized_output.get("calculated_amount")
                obs_by_case.setdefault(tc.case_key, []).append(
                    {
                        "repetition_index": m.repetition_index,
                        "run_id": m.run_id,
                        "status": str(cr.status),
                        "latency_ms": att.latency_ms if att else None,
                        "critical_failed_count": crit_fails,
                        "tool_names": tool_names,
                        "numeric_value": num_val,
                    }
                )
        return compute_consistency_metrics(obs_by_case)

    def cancel_repeat_group(self, *, group_id: str, actor: User) -> RepeatGroupResponse:
        grp = self.db.get(RepeatGroup, group_id)
        if grp is None:
            raise NotFoundError("Repeat group not found.", code="repeat_group_not_found")
        self.projects.require_membership(
            project_id=grp.project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        now = utc_now()
        grp.cancel_requested_at = now
        grp.status = CampaignStatus.CANCELLED
        grp.completed_at = now
        members = (
            self.db.execute(
                select(RepeatGroupMember).where(RepeatGroupMember.repeat_group_id == grp.id)
            )
            .scalars()
            .all()
        )
        for m in members:
            self.runs.cancel_run(run_id=m.run_id, actor=actor)
        self.audit.record(
            action="repeat_group.cancelled",
            resource_type="repeat_group",
            resource_id=grp.id,
            actor_id=actor.id,
            project_id=grp.project_id,
        )
        self.db.commit()
        return self.get_repeat_group(group_id=grp.id, actor=actor)
