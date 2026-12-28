"""Phase 10 AnalyticsService: rate cards, budget admission, live status, and usage/latency analytics."""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError
from app.models.analytics import ModelRateCard, UsageRecord
from app.models.project_member import ProjectRole
from app.models.run import Attempt, CaseRun, Run
from app.models.user import User
from app.schemas.analytics import (
    BudgetPreviewRequest,
    BudgetPreviewResponse,
    LiveStatusResponse,
    RateCardCreateRequest,
    RateCardResponse,
)
from app.services.analytics_engine import (
    check_budget_admission,
    compute_latency_stats,
    estimate_cost_usd,
)
from app.services.audit_service import AuditService
from app.services.project_service import ProjectService

WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}


class AnalyticsService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.projects = ProjectService(db)
        self.audit = AuditService(db)

    def get_live_status(self, *, project_id: str, actor: User) -> LiveStatusResponse:
        self.projects.require_membership(project_id=project_id, actor=actor)
        s = get_settings()
        return LiveStatusResponse(
            enable_live_eval=bool(s.ENABLE_LIVE_EVAL),
            enable_live_judge=bool(s.ENABLE_LIVE_JUDGE),
            enable_finsight_live=bool(s.ENABLE_FINSIGHT_LIVE),
            groq_configured=bool(s.GROQ_API_KEY),
            groq_model=s.GROQ_MODEL or None,
            gemini_configured=bool(s.GOOGLE_API_KEY),
            max_live_model_calls=int(s.MAX_LIVE_MODEL_CALLS),
            max_run_cost_usd=str(s.MAX_RUN_COST_USD),
            request_timeout_seconds=int(s.REQUEST_TIMEOUT_SECONDS),
        )

    def create_rate_card(
        self, *, project_id: str, actor: User, payload: RateCardCreateRequest
    ) -> RateCardResponse:
        self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        rc = ModelRateCard(
            project_id=project_id,
            provider=payload.provider.strip().lower(),
            model_id=payload.model_id.strip(),
            currency=payload.currency.strip().upper(),
            input_price_per_million=payload.input_price_per_million,
            output_price_per_million=payload.output_price_per_million,
            pricing_source=payload.pricing_source.strip(),
            verification_status=payload.verification_status,
            verified_on=payload.verified_on,
            effective_version=payload.effective_version.strip(),
            created_by=actor.id,
        )
        self.db.add(rc)
        self.db.flush()
        self.audit.record(
            action="rate_card.created",
            resource_type="model_rate_card",
            resource_id=rc.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={
                "provider": rc.provider,
                "model_id": rc.model_id,
                "version": rc.effective_version,
                "verification_status": rc.verification_status,
            },
        )
        self.db.commit()
        self.db.refresh(rc)
        return RateCardResponse.model_validate(rc)

    def list_rate_cards(self, *, project_id: str, actor: User) -> list[RateCardResponse]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        rows = (
            self.db.execute(
                select(ModelRateCard)
                .where(ModelRateCard.project_id == project_id)
                .order_by(ModelRateCard.created_at.desc())
            )
            .scalars()
            .all()
        )
        return [RateCardResponse.model_validate(r) for r in rows]

    def preview_budget(
        self, *, project_id: str, actor: User, payload: BudgetPreviewRequest
    ) -> BudgetPreviewResponse:
        self.projects.require_membership(project_id=project_id, actor=actor)
        s = get_settings()
        total_calls = payload.planned_cases + payload.planned_judge_calls
        est_in = total_calls * payload.estimated_input_tokens_per_call
        est_out = total_calls * payload.estimated_output_tokens_per_call

        in_price: Decimal | None = None
        out_price: Decimal | None = None
        rate_card_verified_zero = False
        if payload.rate_card_id:
            rc = self.db.get(ModelRateCard, payload.rate_card_id)
            if rc is None or rc.project_id != project_id:
                raise NotFoundError("Rate card not found.", code="rate_card_not_found")
            in_price = rc.input_price_per_million
            out_price = rc.output_price_per_million
            rate_card_verified_zero = (
                rc.verification_status == "VERIFIED_PROVIDER"
                and in_price == Decimal("0")
                and out_price == Decimal("0")
            )

        est_cost, cost_status = estimate_cost_usd(
            input_tokens=est_in,
            output_tokens=est_out,
            input_price_per_million=in_price,
            output_price_per_million=out_price,
        )
        max_cost = Decimal(str(s.MAX_RUN_COST_USD))
        # Server determines whether free-quota is genuinely verified; client flags cannot bypass paid checks.
        free_quota_verified = payload.execution_mode == "VERIFIED_FREE_QUOTA" and rate_card_verified_zero
        allowed, violations = check_budget_admission(
            planned_cases=payload.planned_cases,
            max_model_calls=int(s.MAX_LIVE_MODEL_CALLS),
            planned_judge_calls=payload.planned_judge_calls,
            max_judge_calls=20,
            estimated_input_tokens=est_in,
            max_input_tokens=50000,
            estimated_output_tokens=est_out,
            max_output_tokens=10000,
            estimated_cost_usd=est_cost,
            max_run_cost_usd=max_cost,
            execution_mode=payload.execution_mode,
            is_live_paid=payload.is_live_paid,
            free_quota_verified=free_quota_verified,
        )
        is_sim = payload.execution_mode == "OFFLINE_SIMULATION"
        if is_sim:
            note = "Simulation preview only; no external provider calls will be dispatched."
        elif payload.execution_mode == "VERIFIED_FREE_QUOTA":
            note = (
                "Server-verified zero-cost free-quota rate card accepted."
                if free_quota_verified
                else "Free-quota mode requires a VERIFIED_PROVIDER rate card priced at $0.00/1M."
            )
        else:
            note = "Paid live execution budget enforced against MAX_RUN_COST_USD."
        return BudgetPreviewResponse(
            allowed=allowed,
            violations=violations,
            execution_mode=payload.execution_mode,
            is_simulation=is_sim,
            enforcement_note=note,
            planned_model_calls=payload.planned_cases,
            planned_judge_calls=payload.planned_judge_calls,
            estimated_input_tokens=est_in,
            estimated_output_tokens=est_out,
            estimated_cost_usd=str(est_cost) if est_cost is not None else None,
            cost_status=cost_status,
            limits={
                "max_live_model_calls": int(s.MAX_LIVE_MODEL_CALLS),
                "max_judge_calls": 20,
                "max_input_tokens": 50000,
                "max_output_tokens": 10000,
                "max_run_cost_usd": str(max_cost),
            },
        )

    def get_usage_analytics(self, *, project_id: str, actor: User) -> dict[str, Any]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        usage_rows = (
            self.db.execute(
                select(UsageRecord).where(UsageRecord.project_id == project_id)
            )
            .scalars()
            .all()
        )
        attempt_lats = list(
            self.db.execute(
                select(Attempt.latency_ms)
                .join(CaseRun, CaseRun.id == Attempt.case_run_id)
                .join(Run, Run.id == CaseRun.run_id)
                .where(Run.project_id == project_id, Attempt.latency_ms.is_not(None))
            )
            .scalars()
            .all()
        )
        total_in = sum(r.input_tokens for r in usage_rows if r.input_tokens is not None)
        total_out = sum(r.output_tokens for r in usage_rows if r.output_tokens is not None)
        has_tokens = any(r.input_tokens is not None or r.output_tokens is not None for r in usage_rows)
        costs = [r.estimated_cost_usd for r in usage_rows if r.estimated_cost_usd is not None]
        has_unknown_cost = any(r.estimated_cost_usd is None for r in usage_rows)

        by_role: dict[str, dict[str, Any]] = {}
        for role in ("TARGET", "JUDGE"):
            r_rows = [r for r in usage_rows if r.role == role]
            r_has_tok = any(r.input_tokens is not None or r.output_tokens is not None for r in r_rows)
            r_costs = [r.estimated_cost_usd for r in r_rows if r.estimated_cost_usd is not None]
            by_role[role] = {
                "usage_record_count": len(r_rows),
                "total_input_tokens": sum(r.input_tokens for r in r_rows if r.input_tokens is not None)
                if r_has_tok
                else None,
                "total_output_tokens": sum(r.output_tokens for r in r_rows if r.output_tokens is not None)
                if r_has_tok
                else None,
                "estimated_cost_usd": str(sum(r_costs)) if r_costs else None,
            }

        if not usage_rows:
            cost_status = "UNKNOWN_OR_NO_LIVE_USAGE"
        elif costs and has_unknown_cost:
            cost_status = "PARTIAL_ESTIMATE"
        elif costs:
            cost_status = "ESTIMATED"
        else:
            cost_status = "UNKNOWN_OR_NO_LIVE_USAGE"

        return {
            "usage_record_count": len(usage_rows),
            "total_input_tokens": total_in if has_tokens else None,
            "total_output_tokens": total_out if has_tokens else None,
            "estimated_cost_usd": str(sum(costs)) if costs else None,
            "cost_status": cost_status,
            "has_unknown_cost_records": has_unknown_cost,
            "by_role": by_role,
            "attempt_latency": compute_latency_stats(attempt_lats),
        }
