"""EvaluatorConfig API routes."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.evaluator import EvaluatorConfigCreateRequest, EvaluatorConfigResponse
from app.services.evaluator_service import EvaluatorService

router = APIRouter(tags=["evaluators"])


@router.post(
    "/projects/{project_id}/evaluators",
    response_model=EvaluatorConfigResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_evaluator_config(
    project_id: str,
    payload: EvaluatorConfigCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvaluatorConfigResponse:
    return EvaluatorService(db).create_config(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/evaluators",
    response_model=PaginatedResponse[EvaluatorConfigResponse],
)
def list_evaluator_configs(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EvaluatorConfigResponse]:
    items, total = EvaluatorService(db).list_configs(
        project_id=project_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/evaluator-configs/{config_id}", response_model=EvaluatorConfigResponse)
def get_evaluator_config(
    config_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvaluatorConfigResponse:
    return EvaluatorService(db).get_config(config_id=config_id, actor=current_user)
