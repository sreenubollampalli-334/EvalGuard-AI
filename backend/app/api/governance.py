"""Phase 5 API routes: comparisons, release policies, reviews, release decisions, and reports."""

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.governance import RegressionClassification
from app.models.user import User
from app.schemas.common import PaginatedResponse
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
from app.services.governance_service import GovernanceService

router = APIRouter(tags=["governance"])


@router.post(
    "/projects/{project_id}/comparisons",
    response_model=ComparisonResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_comparison(
    project_id: str,
    payload: ComparisonCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComparisonResponse:
    return GovernanceService(db).create_comparison(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/comparisons",
    response_model=PaginatedResponse[ComparisonResponse],
)
def list_comparisons(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ComparisonResponse]:
    items, total = GovernanceService(db).list_comparisons(
        project_id=project_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/comparisons/{comparison_id}", response_model=ComparisonResponse)
def get_comparison(
    comparison_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ComparisonResponse:
    return GovernanceService(db).get_comparison(comparison_id=comparison_id, actor=current_user)


@router.get(
    "/comparisons/{comparison_id}/cases",
    response_model=PaginatedResponse[ComparisonResultResponse],
)
def list_comparison_cases(
    comparison_id: str,
    classification: RegressionClassification | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ComparisonResultResponse]:
    items, total = GovernanceService(db).list_comparison_cases(
        comparison_id=comparison_id,
        actor=current_user,
        classification=classification,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.post(
    "/projects/{project_id}/release-policies",
    response_model=ReleasePolicyResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_release_policy(
    project_id: str,
    payload: ReleasePolicyCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReleasePolicyResponse:
    return GovernanceService(db).create_policy(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/release-policies",
    response_model=PaginatedResponse[ReleasePolicyResponse],
)
def list_release_policies(
    project_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReleasePolicyResponse]:
    items, total = GovernanceService(db).list_policies(
        project_id=project_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/release-policies/{policy_id}", response_model=ReleasePolicyResponse)
def get_release_policy(
    policy_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReleasePolicyResponse:
    return GovernanceService(db).get_policy(policy_id=policy_id, actor=current_user)


@router.post(
    "/case-runs/{case_run_id}/reviews",
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_review(
    case_run_id: str,
    payload: ReviewCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReviewResponse:
    return GovernanceService(db).create_review(
        case_run_id=case_run_id, actor=current_user, payload=payload
    )


@router.get("/case-runs/{case_run_id}/reviews", response_model=list[ReviewResponse])
def list_reviews(
    case_run_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReviewResponse]:
    return GovernanceService(db).list_reviews(case_run_id=case_run_id, actor=current_user)


@router.post(
    "/comparisons/{comparison_id}/release-decisions",
    response_model=ReleaseDecisionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_release_decision(
    comparison_id: str,
    payload: ReleaseDecisionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReleaseDecisionResponse:
    return GovernanceService(db).create_release_decision(
        comparison_id=comparison_id, actor=current_user, payload=payload
    )


@router.get(
    "/comparisons/{comparison_id}/release-decisions",
    response_model=list[ReleaseDecisionResponse],
)
def list_release_decisions(
    comparison_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReleaseDecisionResponse]:
    return GovernanceService(db).list_release_decisions(
        comparison_id=comparison_id, actor=current_user
    )


@router.post(
    "/release-decisions/{decision_id}/sign-off",
    response_model=ReleaseDecisionResponse,
)
def sign_off_decision(
    decision_id: str,
    payload: ReleaseSignOffRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReleaseDecisionResponse:
    return GovernanceService(db).sign_off_decision(
        decision_id=decision_id, actor=current_user, payload=payload
    )


@router.post(
    "/comparisons/{comparison_id}/reports",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_report(
    comparison_id: str,
    payload: ReportCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportResponse:
    return GovernanceService(db).create_report(
        comparison_id=comparison_id, actor=current_user, payload=payload
    )


@router.get("/reports/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportResponse:
    report = GovernanceService(db).get_report(report_id=report_id, actor=current_user)
    return ReportResponse.model_validate(report)


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    svc = GovernanceService(db)
    report = svc.get_report(report_id=report_id, actor=current_user)
    body, media_type, filename = svc.serialize_report_download(report)
    return Response(
        content=body,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Report-SHA256": report.content_hash,
        },
    )
