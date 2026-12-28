"""Phase 9 API routes for rubrics, layered judge evaluation, and calibration."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.schemas.advanced_eval import (
    CalibrationRunCreateRequest,
    CalibrationRunResponse,
    JudgeEvaluateRequest,
    JudgeEvaluationResponse,
    RubricCreateRequest,
    RubricResponse,
)
from app.services.advanced_eval_service import AdvancedEvalService

router = APIRouter(tags=["advanced-eval"])


@router.post(
    "/projects/{project_id}/rubrics",
    response_model=RubricResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_rubric(
    project_id: str,
    payload: RubricCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RubricResponse:
    return AdvancedEvalService(db).create_rubric(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get("/projects/{project_id}/rubrics", response_model=list[RubricResponse])
def list_rubrics(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RubricResponse]:
    return AdvancedEvalService(db).list_rubrics(project_id=project_id, actor=current_user)


@router.get("/rubrics/{rubric_id}", response_model=RubricResponse)
def get_rubric(
    rubric_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RubricResponse:
    return AdvancedEvalService(db).get_rubric(rubric_id=rubric_id, actor=current_user)


@router.post(
    "/case-runs/{case_run_id}/judge-evaluate",
    response_model=JudgeEvaluationResponse,
    status_code=status.HTTP_201_CREATED,
)
def judge_evaluate_case(
    case_run_id: str,
    payload: JudgeEvaluateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JudgeEvaluationResponse:
    return AdvancedEvalService(db).evaluate_case_with_judge(
        case_run_id=case_run_id, actor=current_user, payload=payload
    )


@router.get(
    "/case-runs/{case_run_id}/judge-evaluations",
    response_model=list[JudgeEvaluationResponse],
)
def list_judge_evaluations(
    case_run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JudgeEvaluationResponse]:
    return AdvancedEvalService(db).list_judge_evaluations(
        case_run_id=case_run_id, actor=current_user
    )


@router.post(
    "/projects/{project_id}/calibrations",
    response_model=CalibrationRunResponse,
    status_code=status.HTTP_201_CREATED,
)
def run_calibration(
    project_id: str,
    payload: CalibrationRunCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalibrationRunResponse:
    return AdvancedEvalService(db).run_calibration(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get("/projects/{project_id}/calibrations", response_model=list[CalibrationRunResponse])
def list_calibrations(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CalibrationRunResponse]:
    return AdvancedEvalService(db).list_calibrations(project_id=project_id, actor=current_user)


@router.get("/calibrations/{calibration_id}", response_model=CalibrationRunResponse)
def get_calibration(
    calibration_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CalibrationRunResponse:
    return AdvancedEvalService(db).get_calibration(
        calibration_id=calibration_id, actor=current_user
    )
