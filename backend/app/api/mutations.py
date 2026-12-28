"""Phase 8 API routes for mutation testing and repeated-run consistency."""

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.common import PaginatedResponse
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
from app.services.mutation_service import MutationService

router = APIRouter(tags=["mutations"])


@router.post(
    "/projects/{project_id}/mutations",
    response_model=MutationSpecResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_mutation_spec(
    project_id: str,
    payload: MutationSpecCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MutationSpecResponse:
    return MutationService(db).create_spec(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/mutations",
    response_model=PaginatedResponse[MutationSpecResponse],
)
def list_mutation_specs(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MutationSpecResponse]:
    items, total = MutationService(db).list_specs(
        project_id=project_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/mutations/{mutation_id}", response_model=MutationSpecResponse)
def get_mutation_spec(
    mutation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MutationSpecResponse:
    return MutationService(db).get_spec(mutation_id=mutation_id, actor=current_user)


@router.post(
    "/projects/{project_id}/mutation-campaigns",
    response_model=MutationCampaignResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_mutation_campaign(
    project_id: str,
    payload: MutationCampaignCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MutationCampaignResponse:
    return MutationService(db).create_campaign(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/mutation-campaigns",
    response_model=PaginatedResponse[MutationCampaignResponse],
)
def list_mutation_campaigns(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MutationCampaignResponse]:
    items, total = MutationService(db).list_campaigns(
        project_id=project_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/mutation-campaigns/{campaign_id}", response_model=MutationCampaignResponse)
def get_mutation_campaign(
    campaign_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MutationCampaignResponse:
    return MutationService(db).get_campaign(campaign_id=campaign_id, actor=current_user)


@router.get(
    "/mutation-campaigns/{campaign_id}/results",
    response_model=list[MutationResultResponse],
)
def get_mutation_campaign_results(
    campaign_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MutationResultResponse]:
    return MutationService(db).get_campaign_results(campaign_id=campaign_id, actor=current_user)


@router.post("/mutation-campaigns/{campaign_id}/cancel", response_model=MutationCampaignResponse)
def cancel_mutation_campaign(
    campaign_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MutationCampaignResponse:
    return MutationService(db).cancel_campaign(campaign_id=campaign_id, actor=current_user)


@router.post("/mutation-results/{result_id}/exclude", response_model=MutationResultResponse)
def exclude_equivalent_mutant(
    result_id: str,
    payload: MutationExcludeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MutationResultResponse:
    return MutationService(db).exclude_equivalent_mutant(
        result_id=result_id, actor=current_user, payload=payload
    )


@router.post(
    "/projects/{project_id}/repeat-groups",
    response_model=RepeatGroupResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_repeat_group(
    project_id: str,
    payload: RepeatGroupCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepeatGroupResponse:
    return MutationService(db).create_repeat_group(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/repeat-groups",
    response_model=PaginatedResponse[RepeatGroupResponse],
)
def list_repeat_groups(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RepeatGroupResponse]:
    items, total = MutationService(db).list_repeat_groups(
        project_id=project_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/repeat-groups/{group_id}", response_model=RepeatGroupResponse)
def get_repeat_group(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepeatGroupResponse:
    return MutationService(db).get_repeat_group(group_id=group_id, actor=current_user)


@router.get("/repeat-groups/{group_id}/results", response_model=list[dict[str, Any]])
def get_repeat_group_results(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return MutationService(db).get_repeat_group_results(group_id=group_id, actor=current_user)


@router.post("/repeat-groups/{group_id}/cancel", response_model=RepeatGroupResponse)
def cancel_repeat_group(
    group_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RepeatGroupResponse:
    return MutationService(db).cancel_repeat_group(group_id=group_id, actor=current_user)
