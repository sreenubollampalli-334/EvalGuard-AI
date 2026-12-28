"""Target and TargetVersion API routes."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.target import TargetType
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.target import (
    TargetCreateRequest,
    TargetResponse,
    TargetUpdateRequest,
    TargetVersionCreateRequest,
    TargetVersionResponse,
)
from app.services.target_service import TargetService

router = APIRouter(tags=["targets"])


@router.post(
    "/projects/{project_id}/targets",
    response_model=TargetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_target(
    project_id: str,
    payload: TargetCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetResponse:
    return TargetService(db).create_target(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/targets",
    response_model=PaginatedResponse[TargetResponse],
)
def list_targets(
    project_id: str,
    include_archived: bool = Query(default=False),
    target_type: TargetType | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[TargetResponse]:
    items, total = TargetService(db).list_targets(
        project_id=project_id,
        actor=current_user,
        include_archived=include_archived,
        target_type=target_type,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/targets/{target_id}", response_model=TargetResponse)
def get_target(
    target_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetResponse:
    return TargetService(db).get_target(target_id=target_id, actor=current_user)


@router.patch("/targets/{target_id}", response_model=TargetResponse)
def update_target(
    target_id: str,
    payload: TargetUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetResponse:
    return TargetService(db).update_target(target_id=target_id, actor=current_user, payload=payload)


@router.post("/targets/{target_id}/archive", response_model=TargetResponse)
def archive_target(
    target_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetResponse:
    return TargetService(db).archive_target(target_id=target_id, actor=current_user)


@router.post(
    "/targets/{target_id}/versions",
    response_model=TargetVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_target_version(
    target_id: str,
    payload: TargetVersionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetVersionResponse:
    return TargetService(db).create_version(
        target_id=target_id, actor=current_user, payload=payload
    )


@router.get(
    "/targets/{target_id}/versions",
    response_model=PaginatedResponse[TargetVersionResponse],
)
def list_target_versions(
    target_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[TargetVersionResponse]:
    items, total = TargetService(db).list_versions(
        target_id=target_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/target-versions/{version_id}", response_model=TargetVersionResponse)
def get_target_version(
    version_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TargetVersionResponse:
    return TargetService(db).get_version(version_id=version_id, actor=current_user)
