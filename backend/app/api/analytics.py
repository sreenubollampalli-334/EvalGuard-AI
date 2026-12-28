"""Phase 10 API routes for live provider status, rate cards, budget preview, and usage analytics."""

from typing import Any

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.analytics import (
    BudgetPreviewRequest,
    BudgetPreviewResponse,
    LiveStatusResponse,
    RateCardCreateRequest,
    RateCardResponse,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(tags=["live-analytics"])


@router.get("/projects/{project_id}/analytics/status", response_model=LiveStatusResponse)
def get_live_status(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LiveStatusResponse:
    return AnalyticsService(db).get_live_status(project_id=project_id, actor=current_user)


@router.post(
    "/projects/{project_id}/rate-cards",
    response_model=RateCardResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_rate_card(
    project_id: str,
    payload: RateCardCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RateCardResponse:
    return AnalyticsService(db).create_rate_card(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get("/projects/{project_id}/rate-cards", response_model=list[RateCardResponse])
def list_rate_cards(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RateCardResponse]:
    return AnalyticsService(db).list_rate_cards(project_id=project_id, actor=current_user)


@router.post(
    "/projects/{project_id}/budget-preview",
    response_model=BudgetPreviewResponse,
)
def preview_budget(
    project_id: str,
    payload: BudgetPreviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BudgetPreviewResponse:
    return AnalyticsService(db).preview_budget(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get("/projects/{project_id}/analytics/usage")
def get_usage_analytics(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return AnalyticsService(db).get_usage_analytics(project_id=project_id, actor=current_user)
