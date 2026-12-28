"""Phase 9 AdvancedEvalService: rubrics, layered judging with deterministic protection, calibration."""

import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.canonical import sha256_canonical
from app.core.config import REPO_ROOT, get_settings
from app.core.errors import ConflictError, NotFoundError
from app.evaluators.advanced.calibration import compute_calibration_metrics
from app.evaluators.advanced.judge_adapter import (
    FixtureJudgeAdapter,
    GroqLiveJudgeAdapter,
    JudgeContext,
)
from app.models.advanced_eval import CalibrationRun, JudgeEvaluation, RubricVersion
from app.models.project_member import ProjectRole
from app.models.run import AssertionResult, CaseRun, Run
from app.models.user import User
from app.schemas.advanced_eval import (
    CalibrationRunCreateRequest,
    CalibrationRunResponse,
    JudgeEvaluateRequest,
    JudgeEvaluationResponse,
    RubricCreateRequest,
    RubricResponse,
)
from app.services.audit_service import AuditService
from app.services.project_service import ProjectService

WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}

CALIBRATION_FILES = {
    "CALIBRATION_DEV": REPO_ROOT / "evaluation" / "datasets" / "dev" / "phase9_calibration_20.jsonl",
    "HELD_OUT": REPO_ROOT / "evaluation" / "datasets" / "holdout" / "phase9_holdout_30.jsonl",
}


class AdvancedEvalService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.projects = ProjectService(db)
        self.audit = AuditService(db)

    def create_rubric(
        self, *, project_id: str, actor: User, payload: RubricCreateRequest
    ) -> RubricResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot create rubrics.", code="project_archived")

        max_ver = int(
            self.db.execute(
                select(func.coalesce(func.max(RubricVersion.version_number), 0)).where(
                    RubricVersion.project_id == project_id,
                    RubricVersion.rubric_key == payload.rubric_key,
                )
            ).scalar_one()
        )
        dims_list = [d.model_dump() for d in payload.dimensions]
        digest = sha256_canonical(
            {
                "rubric_key": payload.rubric_key,
                "version_number": max_ver + 1,
                "dimensions": dims_list,
                "min_pass_score": payload.min_pass_score,
            }
        )
        rv = RubricVersion(
            project_id=project_id,
            rubric_key=payload.rubric_key.strip(),
            version_number=max_ver + 1,
            name=payload.name.strip(),
            description=payload.description,
            dimensions_json=dims_list,
            min_pass_score=payload.min_pass_score,
            sha256=digest,
            created_by=actor.id,
        )
        self.db.add(rv)
        self.db.flush()
        self.audit.record(
            action="rubric.created",
            resource_type="rubric_version",
            resource_id=rv.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={"rubric_key": rv.rubric_key, "version": rv.version_number},
        )
        self.db.commit()
        self.db.refresh(rv)
        return RubricResponse.model_validate(rv)

    def list_rubrics(
        self, *, project_id: str, actor: User
    ) -> list[RubricResponse]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        rows = (
            self.db.execute(
                select(RubricVersion)
                .where(RubricVersion.project_id == project_id)
                .order_by(RubricVersion.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [RubricResponse.model_validate(r) for r in rows]

    def get_rubric(self, *, rubric_id: str, actor: User) -> RubricResponse:
        rv = self.db.get(RubricVersion, rubric_id)
        if rv is None:
            raise NotFoundError("Rubric version not found.", code="rubric_not_found")
        self.projects.require_membership(project_id=rv.project_id, actor=actor)
        return RubricResponse.model_validate(rv)

    def evaluate_case_with_judge(
        self, *, case_run_id: str, actor: User, payload: JudgeEvaluateRequest
    ) -> JudgeEvaluationResponse:
        cr = self.db.get(CaseRun, case_run_id)
        if cr is None:
            raise NotFoundError("Case run not found.", code="case_run_not_found")
        run = self.db.get(Run, cr.run_id)
        assert run is not None
        self.projects.require_membership(
            project_id=run.project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        rv = self.db.get(RubricVersion, payload.rubric_version_id)
        if rv is None or rv.project_id != run.project_id:
            raise NotFoundError("Rubric version not found.", code="rubric_not_found")

        # Layer 1 protection: check if ANY critical deterministic assertion already failed.
        crit_fails = int(
            self.db.execute(
                select(func.count(AssertionResult.id)).where(
                    AssertionResult.case_run_id == cr.id,
                    AssertionResult.severity == "CRITICAL",
                    AssertionResult.verdict == "FAIL",
                )
            ).scalar_one()
        )

        adapter = (
            GroqLiveJudgeAdapter(get_settings())
            if payload.judge_mode == "LIVE_GROQ"
            else FixtureJudgeAdapter()
        )
        dim_keys = [str(d.get("key") or d.get("label") or "quality") for d in rv.dimensions_json]
        jres = adapter.evaluate(
            JudgeContext(
                case_key=cr.id[:8],
                question=payload.question,
                response_text=payload.response_text,
                retrieved_evidence=payload.retrieved_evidence,
                claims=payload.claims,
            ),
            rubric_version=f"{rv.rubric_key}:v{rv.version_number}",
            dimensions=dim_keys,
            min_pass_score=rv.min_pass_score,
        )

        overridden = False
        final_verdict = jres.verdict
        justification = jres.justification
        if crit_fails > 0 and final_verdict != "FAIL":
            final_verdict = "FAIL"
            overridden = True
            justification = (
                f"Overridden by Layer-1 deterministic protection ({crit_fails} critical deterministic failure(s)). "
                f"Original judge verdict was {jres.verdict}: {jres.justification}"
            )

        rec = JudgeEvaluation(
            project_id=run.project_id,
            run_id=run.id,
            case_run_id=cr.id,
            rubric_version_id=rv.id,
            judge_mode=jres.judge_mode,
            judge_identity=jres.judge_identity,
            judge_model_id=jres.judge_model_id,
            verdict=final_verdict,
            confidence_label=jres.confidence_label,
            dimension_scores_json=jres.dimension_scores,
            claim_results_json=[c.model_dump(mode="json") for c in jres.claim_results],
            groundedness_metrics_json=jres.groundedness_metrics,
            evidence_references_json=jres.evidence_references,
            justification=justification,
            usage_json=jres.usage,
            latency_ms=jres.latency_ms,
            error_code=jres.error_code,
            overridden_by_deterministic=overridden,
        )
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        return JudgeEvaluationResponse.model_validate(rec)

    def list_judge_evaluations(
        self, *, case_run_id: str, actor: User
    ) -> list[JudgeEvaluationResponse]:
        cr = self.db.get(CaseRun, case_run_id)
        if cr is None:
            raise NotFoundError("Case run not found.", code="case_run_not_found")
        run = self.db.get(Run, cr.run_id)
        assert run is not None
        self.projects.require_membership(project_id=run.project_id, actor=actor)
        rows = (
            self.db.execute(
                select(JudgeEvaluation)
                .where(JudgeEvaluation.case_run_id == case_run_id)
                .order_by(JudgeEvaluation.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [JudgeEvaluationResponse.model_validate(r) for r in rows]

    def run_calibration(
        self, *, project_id: str, actor: User, payload: CalibrationRunCreateRequest
    ) -> CalibrationRunResponse:
        self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        rv = self.db.get(RubricVersion, payload.rubric_version_id)
        if rv is None or rv.project_id != project_id:
            raise NotFoundError("Rubric version not found.", code="rubric_not_found")

        adapter = (
            GroqLiveJudgeAdapter(get_settings())
            if payload.judge_mode == "LIVE_GROQ"
            else FixtureJudgeAdapter()
        )
        ds_path = CALIBRATION_FILES[payload.dataset_label]
        examples = [
            json.loads(line)
            for line in ds_path.read_text(encoding="utf-8").strip().splitlines()
            if line.strip()
        ]
        dim_keys = [str(d.get("key") or "quality") for d in rv.dimensions_json]
        pairs: list[dict[str, str]] = []
        results_list: list[dict[str, Any]] = []

        for ex in examples:
            jres = adapter.evaluate(
                JudgeContext(
                    case_key=ex["case_id"],
                    question=ex["question"],
                    response_text=ex["response_text"],
                    retrieved_evidence=ex.get("retrieved_evidence") or {},
                    expected_verdict=ex.get("simulated_judge_hint"),
                    claims=ex.get("claims") or [],
                ),
                rubric_version=f"{rv.rubric_key}:v{rv.version_number}",
                dimensions=dim_keys,
                min_pass_score=rv.min_pass_score,
            )
            ref = str(ex["reference_label"])
            pairs.append({"reference": ref, "predicted": jres.verdict})
            results_list.append(
                {
                    "case_id": ex["case_id"],
                    "category": ex.get("category"),
                    "reference_label": ref,
                    "predicted_verdict": jres.verdict,
                    "agreed": ref == jres.verdict,
                    "groundedness": jres.groundedness_metrics,
                }
            )

        metrics, matrix = compute_calibration_metrics(pairs)
        cal = CalibrationRun(
            project_id=project_id,
            rubric_version_id=rv.id,
            judge_mode=payload.judge_mode,
            dataset_label=payload.dataset_label,
            label_provenance="synthetic_unreviewed",
            total_examples=len(examples),
            metrics_json=metrics,
            confusion_matrix_json=matrix,
            results_json=results_list,
            created_by=actor.id,
        )
        self.db.add(cal)
        self.db.flush()
        self.audit.record(
            action="calibration.executed",
            resource_type="calibration_run",
            resource_id=cal.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={"dataset": payload.dataset_label, "judge_mode": payload.judge_mode, "total": len(examples)},
        )
        self.db.commit()
        self.db.refresh(cal)
        return CalibrationRunResponse.model_validate(cal)

    def list_calibrations(
        self, *, project_id: str, actor: User
    ) -> list[CalibrationRunResponse]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        rows = (
            self.db.execute(
                select(CalibrationRun)
                .where(CalibrationRun.project_id == project_id)
                .order_by(CalibrationRun.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [CalibrationRunResponse.model_validate(r) for r in rows]

    def get_calibration(self, *, calibration_id: str, actor: User) -> CalibrationRunResponse:
        cal = self.db.get(CalibrationRun, calibration_id)
        if cal is None:
            raise NotFoundError("Calibration run not found.", code="calibration_not_found")
        self.projects.require_membership(project_id=cal.project_id, actor=actor)
        return CalibrationRunResponse.model_validate(cal)
