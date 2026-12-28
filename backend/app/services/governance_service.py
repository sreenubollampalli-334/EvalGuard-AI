"""Phase 5 GovernanceService: comparisons, policies, reviews, release decisions, and reports."""

import html
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.canonical import sha256_canonical
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.core.logging import sanitize_mapping
from app.database.base import utc_now
from app.models.dataset import TestCase
from app.models.governance import (
    Comparison,
    ComparisonResult,
    GateRecommendation,
    RegressionClassification,
    ReleaseDecision,
    ReleasePolicy,
    Report,
    Review,
    SignOffStatus,
)
from app.models.project_member import ProjectRole
from app.models.run import AssertionResult, Attempt, CaseRun, Run, RunStatus
from app.models.target import TargetVersion
from app.models.user import User
from app.schemas.governance import (
    ComparisonCreateRequest,
    ComparisonResponse,
    ComparisonResultResponse,
    ReleaseDecisionCreateRequest,
    ReleaseDecisionResponse,
    ReleasePolicyCreateRequest,
    ReleasePolicyResponse,
    ReleaseSignOffRequest,
    ReportCreateRequest,
    ReportResponse,
    ReviewCreateRequest,
    ReviewResponse,
)
from app.services.audit_service import AuditService
from app.services.comparison_engine import (
    attribute_failure,
    classify_pair,
    compare_assertions,
    compute_comparison_summary,
)
from app.services.project_service import ProjectService
from app.services.release_gate import evaluate_release_gate

DEV_WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}
OWNER_ONLY = {ProjectRole.OWNER}
REVIEWER_ONLY = {ProjectRole.REVIEWER}
REVIEW_ROLES = {ProjectRole.REVIEWER, ProjectRole.OWNER}
FINISHED_RUN_STATUSES = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED}


def _render_html_report(snapshot: dict[str, Any], content_hash: str) -> str:
    """Render an escaped, readable immutable HTML comparison report."""
    esc = html.escape
    s = snapshot.get("summary", {})
    rows_html = []
    for item in snapshot.get("cases", []):
        diff = item.get("sanitized_evidence_difference") or {}
        rows_html.append(
            "<tr>"
            f"<td>{esc(str(diff.get('case_key', item.get('test_case_id', ''))))}</td>"
            f"<td>{esc(str(item.get('baseline_status') or '—'))}</td>"
            f"<td>{esc(str(item.get('candidate_status') or '—'))}</td>"
            f"<td><strong>{esc(str(item.get('classification', '')))}</strong></td>"
            f"<td>{esc(str(item.get('criticality', '')))}</td>"
            "</tr>"
        )
    dec = snapshot.get("release_decision") or {}
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>EvalGuard AI Comparison Report</title>"
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#10243c}"
        "table{border-collapse:collapse;width:100%;margin-top:1rem}"
        "th,td{border:1px solid #d7dee8;padding:.5rem;text-align:left}"
        "th{background:#10243c;color:#fff}.meta{color:#526577;font-size:.9rem}</style></head><body>"
        f"<h1>EvalGuard AI — Comparison Report</h1>"
        f"<p class='meta'>Report SHA-256: <code>{esc(content_hash)}</code> · "
        f"Generated: {esc(str(snapshot.get('generated_at', '')))}</p>"
        f"<p><strong>Baseline Run:</strong> {esc(str(snapshot.get('baseline_run_id', '')))} | "
        f"<strong>Candidate Run:</strong> {esc(str(snapshot.get('candidate_run_id', '')))}</p>"
        f"<p><strong>Regressions:</strong> {esc(str(s.get('regression_count', 0)))} | "
        f"<strong>Improvements:</strong> {esc(str(s.get('improvement_count', 0)))} | "
        f"<strong>Critical Failures:</strong> {esc(str(s.get('critical_failed_assertions', 0)))}</p>"
        f"<p><strong>Gate Recommendation:</strong> {esc(str(dec.get('recommendation', 'N/A')))} | "
        f"<strong>Sign-off:</strong> {esc(str(dec.get('sign_off_status', 'N/A')))}</p>"
        "<table><thead><tr><th>Case Key</th><th>Baseline</th><th>Candidate</th>"
        "<th>Classification</th><th>Criticality</th></tr></thead><tbody>"
        + "".join(rows_html)
        + "</tbody></table></body></html>"
    )


class GovernanceService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.projects = ProjectService(db)
        self.audit = AuditService(db)

    def _assertion_dicts(self, case_run_id: str | None) -> list[dict[str, Any]]:
        if not case_run_id:
            return []
        rows = (
            self.db.execute(
                select(AssertionResult).where(AssertionResult.case_run_id == case_run_id)
            )
            .scalars()
            .all()
        )
        return [
            {
                "rule_key": a.rule_key,
                "rule_type": a.rule_type,
                "severity": a.severity,
                "verdict": a.verdict,
                "expected_json": a.expected_json,
                "observed_json": a.observed_json,
                "evidence_reference": a.evidence_reference,
                "reason": a.reason,
            }
            for a in rows
        ]

    def _latest_attempt_info(self, case_run_id: str | None) -> tuple[int | None, str | None]:
        if not case_run_id:
            return None, None
        att = (
            self.db.execute(
                select(Attempt)
                .where(Attempt.case_run_id == case_run_id)
                .order_by(Attempt.attempt_number.desc())
                .limit(1)
            )
            .scalars()
            .first()
        )
        if att is None:
            return None, None
        return att.latency_ms, att.error_code

    def create_comparison(
        self, *, project_id: str, actor: User, payload: ComparisonCreateRequest
    ) -> ComparisonResponse:
        self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=DEV_WRITE_ROLES
        )
        base_run = self.db.get(Run, payload.baseline_run_id)
        cand_run = self.db.get(Run, payload.candidate_run_id)
        if base_run is None or base_run.project_id != project_id:
            raise NotFoundError("Baseline run not found.", code="baseline_run_not_found")
        if cand_run is None or cand_run.project_id != project_id:
            raise NotFoundError("Candidate run not found.", code="candidate_run_not_found")
        if base_run.id == cand_run.id:
            raise BadRequestError("Baseline and candidate runs must be different.", code="same_run")
        if RunStatus(base_run.status) not in FINISHED_RUN_STATUSES:
            raise ConflictError("Baseline run has not finished executing.", code="run_not_finished")
        if RunStatus(cand_run.status) not in FINISHED_RUN_STATUSES:
            raise ConflictError("Candidate run has not finished executing.", code="run_not_finished")
        if base_run.mode != cand_run.mode:
            raise BadRequestError("Runs have incompatible execution modes.", code="incompatible_mode")
        if base_run.dataset_sha256 != cand_run.dataset_sha256:
            raise BadRequestError(
                "Runs use incompatible dataset snapshots (SHA-256 mismatch).",
                code="incompatible_dataset",
            )
        if base_run.evaluator_sha256 != cand_run.evaluator_sha256:
            raise BadRequestError(
                "Runs use incompatible evaluator configurations (SHA-256 mismatch).",
                code="incompatible_evaluator",
            )

        base_tv = self.db.get(TargetVersion, base_run.target_version_id)
        cand_tv = self.db.get(TargetVersion, cand_run.target_version_id)
        if base_tv is None or cand_tv is None or base_tv.target_id != cand_tv.target_id:
            raise BadRequestError(
                "Runs must target the same registered target application.",
                code="incompatible_target",
            )

        base_rows = self.db.execute(
            select(CaseRun, TestCase)
            .join(TestCase, TestCase.id == CaseRun.test_case_id)
            .where(CaseRun.run_id == base_run.id)
        ).all()
        cand_rows = self.db.execute(
            select(CaseRun, TestCase)
            .join(TestCase, TestCase.id == CaseRun.test_case_id)
            .where(CaseRun.run_id == cand_run.id)
        ).all()

        base_by_key = {tc.case_key: (cr, tc) for cr, tc in base_rows}
        cand_by_key = {tc.case_key: (cr, tc) for cr, tc in cand_rows}
        all_keys = sorted(set(base_by_key) | set(cand_by_key))
        compatible_scope = set(base_by_key) == set(cand_by_key)

        pairs_for_summary: list[dict[str, Any]] = []
        result_models: list[ComparisonResult] = []
        base_latencies: list[int] = []
        cand_latencies: list[int] = []

        comp = Comparison(
            project_id=project_id,
            baseline_run_id=base_run.id,
            candidate_run_id=cand_run.id,
            algorithm_version="v1.0",
            immutable_summary_json={},
            created_by=actor.id,
        )
        self.db.add(comp)
        self.db.flush()

        for key in all_keys:
            b_pair = base_by_key.get(key)
            c_pair = cand_by_key.get(key)
            b_cr, b_tc = b_pair if b_pair else (None, None)
            c_cr, c_tc = c_pair if c_pair else (None, None)
            tc = c_tc or b_tc
            assert tc is not None

            bs = str(b_cr.status) if b_cr else None
            cs = str(c_cr.status) if c_cr else None
            classification = classify_pair(bs, cs)

            b_asserts = self._assertion_dicts(b_cr.id if b_cr else None)
            c_asserts = self._assertion_dicts(c_cr.id if c_cr else None)
            b_lat, _ = self._latest_attempt_info(b_cr.id if b_cr else None)
            c_lat, c_err = self._latest_attempt_info(c_cr.id if c_cr else None)
            if b_lat is not None:
                base_latencies.append(b_lat)
            if c_lat is not None:
                cand_latencies.append(c_lat)

            diff_info = compare_assertions(b_asserts, c_asserts)
            attributions = attribute_failure(c_asserts, c_err) if cs == "FAILED" else []
            cand_crit_failed = sum(
                1 for a in c_asserts if a["severity"] == "CRITICAL" and a["verdict"] == "FAIL"
            )
            missing_crit_ev = sum(
                1
                for att in attributions
                if att["severity"] == "CRITICAL"
                and att["category"] in {"MISSING_REQUIRED_EVIDENCE", "MISSING_APPROVAL"}
            )
            evidence_diff = sanitize_mapping(
                {
                    "case_key": key,
                    "category": str(tc.category),
                    "assertion_diffs": diff_info["assertion_diffs"],
                    "new_critical_failures": diff_info["new_critical_failures"],
                    "candidate_critical_failed_count": cand_crit_failed,
                    "missing_critical_evidence_count": missing_crit_ev,
                    "attributions": attributions,
                }
            )
            pairs_for_summary.append(
                {
                    "baseline_status": bs,
                    "candidate_status": cs,
                    "classification": classification.value,
                    "evidence_diff": evidence_diff,
                }
            )
            result_models.append(
                ComparisonResult(
                    comparison_id=comp.id,
                    test_case_id=tc.id,
                    baseline_case_run_id=b_cr.id if b_cr else None,
                    candidate_case_run_id=c_cr.id if c_cr else None,
                    baseline_status=bs,
                    candidate_status=cs,
                    classification=classification.value,
                    criticality=str(tc.severity),
                    sanitized_evidence_difference=evidence_diff,
                )
            )

        summary = compute_comparison_summary(
            pairs_for_summary,
            baseline_total=len(base_rows),
            candidate_total=len(cand_rows),
            baseline_latencies=base_latencies,
            candidate_latencies=cand_latencies,
            compatible_scope=compatible_scope,
        )
        comp.immutable_summary_json = summary
        self.db.add_all(result_models)
        self.audit.record(
            action="comparison.created",
            resource_type="comparison",
            resource_id=comp.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={
                "baseline_run_id": base_run.id,
                "candidate_run_id": cand_run.id,
                "regression_count": summary["regression_count"],
            },
        )
        self.db.commit()
        self.db.refresh(comp)
        return ComparisonResponse.model_validate(comp)

    def _require_comparison(self, comparison_id: str, actor: User) -> Comparison:
        comp = self.db.get(Comparison, comparison_id)
        if comp is None:
            raise NotFoundError("Comparison not found.", code="comparison_not_found")
        self.projects.require_membership(project_id=comp.project_id, actor=actor)
        return comp

    def list_comparisons(
        self, *, project_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[ComparisonResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        base = select(Comparison).where(Comparison.project_id == project_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(Comparison.created_at.desc(), Comparison.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [ComparisonResponse.model_validate(r) for r in rows], total

    def get_comparison(self, *, comparison_id: str, actor: User) -> ComparisonResponse:
        return ComparisonResponse.model_validate(self._require_comparison(comparison_id, actor))

    def list_comparison_cases(
        self,
        *,
        comparison_id: str,
        actor: User,
        classification: RegressionClassification | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[ComparisonResultResponse], int]:
        self._require_comparison(comparison_id, actor)
        base = select(ComparisonResult).where(ComparisonResult.comparison_id == comparison_id)
        if classification is not None:
            base = base.where(ComparisonResult.classification == classification.value)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(ComparisonResult.criticality.desc(), ComparisonResult.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [ComparisonResultResponse.model_validate(r) for r in rows], total

    def create_policy(
        self, *, project_id: str, actor: User, payload: ReleasePolicyCreateRequest
    ) -> ReleasePolicyResponse:
        self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=OWNER_ONLY
        )
        next_ver = (
            int(
                self.db.execute(
                    select(func.coalesce(func.max(ReleasePolicy.version_number), 0)).where(
                        ReleasePolicy.project_id == project_id,
                        ReleasePolicy.name == payload.name,
                    )
                ).scalar_one()
            )
            + 1
        )
        digest = sha256_canonical(payload.model_dump(mode="json"))
        policy = ReleasePolicy(
            project_id=project_id,
            name=payload.name,
            version_number=next_ver,
            min_evaluation_coverage=payload.min_evaluation_coverage,
            min_decided_pass_rate=payload.min_decided_pass_rate,
            max_regressions=payload.max_regressions,
            block_on_critical_failure=True,
            block_on_missing_critical_evidence=True,
            require_human_review_for_unresolved=payload.require_human_review_for_unresolved,
            require_release_sign_off=payload.require_release_sign_off,
            sha256=digest,
            created_by=actor.id,
        )
        self.db.add(policy)
        self.db.flush()
        self.audit.record(
            action="release_policy.created",
            resource_type="release_policy",
            resource_id=policy.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={"name": policy.name, "version_number": next_ver, "sha256": digest},
        )
        self.db.commit()
        self.db.refresh(policy)
        return ReleasePolicyResponse.model_validate(policy)

    def list_policies(
        self, *, project_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[ReleasePolicyResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        base = select(ReleasePolicy).where(ReleasePolicy.project_id == project_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(ReleasePolicy.name.asc(), ReleasePolicy.version_number.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return [ReleasePolicyResponse.model_validate(r) for r in rows], total

    def get_policy(self, *, policy_id: str, actor: User) -> ReleasePolicyResponse:
        policy = self.db.get(ReleasePolicy, policy_id)
        if policy is None:
            raise NotFoundError("Release policy not found.", code="release_policy_not_found")
        self.projects.require_membership(project_id=policy.project_id, actor=actor)
        return ReleasePolicyResponse.model_validate(policy)

    def create_review(
        self, *, case_run_id: str, actor: User, payload: ReviewCreateRequest
    ) -> ReviewResponse:
        cr = self.db.get(CaseRun, case_run_id)
        if cr is None:
            raise NotFoundError("Case run not found.", code="case_run_not_found")
        run = self.db.get(Run, cr.run_id)
        assert run is not None
        self.projects.require_membership(
            project_id=run.project_id, actor=actor, allowed_roles=REVIEW_ROLES
        )
        # Optimistic concurrency check on review_version.
        latest_ver = int(
            self.db.execute(
                select(func.coalesce(func.max(Review.review_version), 0)).where(
                    Review.case_run_id == case_run_id
                )
            ).scalar_one()
        )
        if payload.expected_review_version != latest_ver:
            raise ConflictError(
                f"Review version conflict: expected {payload.expected_review_version}, "
                f"current is {latest_ver}.",
                code="review_version_conflict",
            )
        review = Review(
            case_run_id=case_run_id,
            reviewer_id=actor.id,
            review_version=latest_ver + 1,
            decision=payload.decision.value,
            reason=payload.reason.strip(),
            evidence_reference=payload.evidence_reference,
        )
        self.db.add(review)
        try:
            self.db.flush()
            self.audit.record(
                action="review.created",
                resource_type="review",
                resource_id=review.id,
                actor_id=actor.id,
                project_id=run.project_id,
                metadata={"case_run_id": case_run_id, "decision": review.decision},
            )
            self.db.commit()
            self.db.refresh(review)
            return ReviewResponse.model_validate(review)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError("Concurrent review conflict.", code="review_version_conflict") from exc

    def list_reviews(self, *, case_run_id: str, actor: User) -> list[ReviewResponse]:
        cr = self.db.get(CaseRun, case_run_id)
        if cr is None:
            raise NotFoundError("Case run not found.", code="case_run_not_found")
        run = self.db.get(Run, cr.run_id)
        assert run is not None
        self.projects.require_membership(project_id=run.project_id, actor=actor)
        rows = (
            self.db.execute(
                select(Review)
                .where(Review.case_run_id == case_run_id)
                .order_by(Review.review_version.desc())
            )
            .scalars()
            .all()
        )
        return [ReviewResponse.model_validate(r) for r in rows]

    def create_release_decision(
        self, *, comparison_id: str, actor: User, payload: ReleaseDecisionCreateRequest
    ) -> ReleaseDecisionResponse:
        comp = self._require_comparison(comparison_id, actor)
        self.projects.require_membership(
            project_id=comp.project_id, actor=actor, allowed_roles=DEV_WRITE_ROLES
        )
        policy = self.db.get(ReleasePolicy, payload.release_policy_id)
        if policy is None or policy.project_id != comp.project_id:
            raise NotFoundError("Release policy not found.", code="release_policy_not_found")

        # Determine unresolved candidate case reviews.
        comp_cases = (
            self.db.execute(
                select(ComparisonResult).where(ComparisonResult.comparison_id == comp.id)
            )
            .scalars()
            .all()
        )
        review_snapshot: list[dict[str, Any]] = []
        unresolved_count = 0
        for row in comp_cases:
            if row.candidate_status == "REVIEW_REQUIRED" and row.candidate_case_run_id:
                latest_rev = (
                    self.db.execute(
                        select(Review)
                        .where(Review.case_run_id == row.candidate_case_run_id)
                        .order_by(Review.review_version.desc())
                        .limit(1)
                    )
                    .scalars()
                    .first()
                )
                if latest_rev is None or latest_rev.decision == "INCONCLUSIVE":
                    unresolved_count += 1
                review_snapshot.append(
                    {
                        "case_run_id": row.candidate_case_run_id,
                        "latest_review_version": latest_rev.review_version if latest_rev else 0,
                        "decision": latest_rev.decision if latest_rev else None,
                    }
                )

        policy_dict = {
            "min_evaluation_coverage": policy.min_evaluation_coverage,
            "min_decided_pass_rate": policy.min_decided_pass_rate,
            "max_regressions": policy.max_regressions,
            "require_human_review_for_unresolved": policy.require_human_review_for_unresolved,
        }
        recommendation, reasons = evaluate_release_gate(
            summary=comp.immutable_summary_json,
            policy=policy_dict,
            unresolved_review_count=unresolved_count,
        )
        rev_hash = sha256_canonical(review_snapshot)

        decision = ReleaseDecision(
            project_id=comp.project_id,
            comparison_id=comp.id,
            release_policy_id=policy.id,
            recommendation=recommendation.value,
            reasons_json=reasons,
            review_snapshot_hash=rev_hash,
            sign_off_status=SignOffStatus.NOT_APPROVED.value,
            created_by=actor.id,
        )
        self.db.add(decision)
        self.db.flush()
        self.audit.record(
            action="release_decision.created",
            resource_type="release_decision",
            resource_id=decision.id,
            actor_id=actor.id,
            project_id=comp.project_id,
            metadata={"recommendation": recommendation.value, "policy_id": policy.id},
        )
        self.db.commit()
        self.db.refresh(decision)
        return ReleaseDecisionResponse.model_validate(decision)

    def list_release_decisions(
        self, *, comparison_id: str, actor: User
    ) -> list[ReleaseDecisionResponse]:
        self._require_comparison(comparison_id, actor)
        rows = (
            self.db.execute(
                select(ReleaseDecision)
                .where(ReleaseDecision.comparison_id == comparison_id)
                .order_by(ReleaseDecision.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [ReleaseDecisionResponse.model_validate(r) for r in rows]

    def sign_off_decision(
        self, *, decision_id: str, actor: User, payload: ReleaseSignOffRequest
    ) -> ReleaseDecisionResponse:
        decision = self.db.get(ReleaseDecision, decision_id)
        if decision is None:
            raise NotFoundError("Release decision not found.", code="release_decision_not_found")
        # Separate reviewer authority: OWNER or REVIEWER (never DEVELOPER).
        self.projects.require_membership(
            project_id=decision.project_id, actor=actor, allowed_roles=REVIEW_ROLES
        )
        if (
            payload.sign_off_status == "APPROVED"
            and decision.recommendation == GateRecommendation.NO_GO.value
        ):
            raise ConflictError(
                "Cannot approve a NO_GO release decision. Mandatory critical or policy gates failed.",
                code="cannot_override_no_go",
            )
        decision.sign_off_status = payload.sign_off_status
        decision.signed_off_by = actor.id
        decision.sign_off_reason = payload.reason.strip()
        decision.signed_off_at = utc_now()
        self.audit.record(
            action="release_decision.signed_off",
            resource_type="release_decision",
            resource_id=decision.id,
            actor_id=actor.id,
            project_id=decision.project_id,
            metadata={"sign_off_status": payload.sign_off_status},
        )
        self.db.commit()
        self.db.refresh(decision)
        return ReleaseDecisionResponse.model_validate(decision)

    def create_report(
        self, *, comparison_id: str, actor: User, payload: ReportCreateRequest
    ) -> ReportResponse:
        comp = self._require_comparison(comparison_id, actor)
        cases = (
            self.db.execute(
                select(ComparisonResult).where(ComparisonResult.comparison_id == comp.id)
            )
            .scalars()
            .all()
        )
        decision = None
        if payload.release_decision_id:
            dec = self.db.get(ReleaseDecision, payload.release_decision_id)
            if dec is None or dec.comparison_id != comp.id:
                raise NotFoundError("Release decision not found.", code="release_decision_not_found")
            decision = {
                "id": dec.id,
                "release_policy_id": dec.release_policy_id,
                "recommendation": dec.recommendation,
                "reasons_json": dec.reasons_json,
                "sign_off_status": dec.sign_off_status,
            }
        snapshot = sanitize_mapping(
            {
                "report_version": "1.0",
                "generated_at": utc_now().isoformat(),
                "project_id": comp.project_id,
                "comparison_id": comp.id,
                "baseline_run_id": comp.baseline_run_id,
                "candidate_run_id": comp.candidate_run_id,
                "algorithm_version": comp.algorithm_version,
                "summary": comp.immutable_summary_json,
                "release_decision": decision,
                "cases": [
                    {
                        "test_case_id": c.test_case_id,
                        "baseline_status": c.baseline_status,
                        "candidate_status": c.candidate_status,
                        "classification": c.classification,
                        "criticality": c.criticality,
                        "sanitized_evidence_difference": c.sanitized_evidence_difference,
                    }
                    for c in cases
                ],
                "limitations": [
                    "Offline fixture evaluation only; no live model or FinSight execution.",
                    "Qualitative grounding checks remain REVIEW_REQUIRED until Phase 9.",
                ],
            }
        )
        content_hash = sha256_canonical(snapshot)
        rendered_html = (
            _render_html_report(snapshot, content_hash) if payload.format == "html" else None
        )
        report = Report(
            project_id=comp.project_id,
            comparison_id=comp.id,
            release_decision_id=payload.release_decision_id,
            format=payload.format,
            content_hash=content_hash,
            snapshot_json=snapshot,
            rendered_html=rendered_html,
            created_by=actor.id,
        )
        self.db.add(report)
        self.db.flush()
        self.audit.record(
            action="report.created",
            resource_type="report",
            resource_id=report.id,
            actor_id=actor.id,
            project_id=comp.project_id,
            metadata={"format": payload.format, "content_hash": content_hash},
        )
        self.db.commit()
        self.db.refresh(report)
        return ReportResponse.model_validate(report)

    def get_report(self, *, report_id: str, actor: User) -> Report:
        report = self.db.get(Report, report_id)
        if report is None:
            raise NotFoundError("Report not found.", code="report_not_found")
        self.projects.require_membership(project_id=report.project_id, actor=actor)
        return report

    def serialize_report_download(self, report: Report) -> tuple[str, str, str]:
        if report.format == "html" and report.rendered_html:
            return report.rendered_html, "text/html; charset=utf-8", f"report-{report.id[:8]}.html"
        return (
            json.dumps(report.snapshot_json, indent=2),
            "application/json",
            f"report-{report.id[:8]}.json",
        )
