"""Dataset, import, DatasetVersion, and TestCase API routes."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_current_user, get_db
from app.core.config import Settings
from app.models.dataset import SeverityLevel, TestCaseCategory
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.dataset import (
    DatasetCreateRequest,
    DatasetImportPreviewResponse,
    DatasetImportRequest,
    DatasetResponse,
    DatasetUpdateRequest,
    DatasetVersionCreateRequest,
    DatasetVersionResponse,
    TestCaseResponse,
)
from app.services.dataset_service import DatasetService

router = APIRouter(tags=["datasets"])


@router.post(
    "/projects/{project_id}/datasets",
    response_model=DatasetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_dataset(
    project_id: str,
    payload: DatasetCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    return DatasetService(db, settings).create_dataset(
        project_id=project_id, actor=current_user, payload=payload
    )


@router.get(
    "/projects/{project_id}/datasets",
    response_model=PaginatedResponse[DatasetResponse],
)
def list_datasets(
    project_id: str,
    include_archived: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PaginatedResponse[DatasetResponse]:
    items, total = DatasetService(db, settings).list_datasets(
        project_id=project_id,
        actor=current_user,
        include_archived=include_archived,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/datasets/{dataset_id}", response_model=DatasetResponse)
def get_dataset(
    dataset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    return DatasetService(db, settings).get_dataset(dataset_id=dataset_id, actor=current_user)


@router.patch("/datasets/{dataset_id}", response_model=DatasetResponse)
def update_dataset(
    dataset_id: str,
    payload: DatasetUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    return DatasetService(db, settings).update_dataset(
        dataset_id=dataset_id, actor=current_user, payload=payload
    )


@router.post("/datasets/{dataset_id}/archive", response_model=DatasetResponse)
def archive_dataset(
    dataset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetResponse:
    return DatasetService(db, settings).archive_dataset(dataset_id=dataset_id, actor=current_user)


@router.post(
    "/datasets/{dataset_id}/import/preview",
    response_model=DatasetImportPreviewResponse,
)
def preview_import(
    dataset_id: str,
    payload: DatasetImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetImportPreviewResponse:
    return DatasetService(db, settings).preview_import(
        dataset_id=dataset_id,
        actor=current_user,
        fmt=payload.format,
        content=payload.content,
    )


@router.post(
    "/datasets/{dataset_id}/import",
    response_model=DatasetVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def import_dataset(
    dataset_id: str,
    payload: DatasetImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetVersionResponse:
    return DatasetService(db, settings).import_and_publish(
        dataset_id=dataset_id,
        actor=current_user,
        fmt=payload.format,
        content=payload.content,
        label=payload.label,
    )


@router.post(
    "/datasets/{dataset_id}/versions",
    response_model=DatasetVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_dataset_version(
    dataset_id: str,
    payload: DatasetVersionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetVersionResponse:
    return DatasetService(db, settings).create_version(
        dataset_id=dataset_id, actor=current_user, payload=payload
    )


@router.get(
    "/datasets/{dataset_id}/versions",
    response_model=PaginatedResponse[DatasetVersionResponse],
)
def list_dataset_versions(
    dataset_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PaginatedResponse[DatasetVersionResponse]:
    items, total = DatasetService(db, settings).list_versions(
        dataset_id=dataset_id, actor=current_user, page=page, page_size=page_size
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/dataset-versions/{version_id}", response_model=DatasetVersionResponse)
def get_dataset_version(
    version_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> DatasetVersionResponse:
    return DatasetService(db, settings).get_version(version_id=version_id, actor=current_user)


@router.get(
    "/dataset-versions/{version_id}/cases",
    response_model=PaginatedResponse[TestCaseResponse],
)
def list_test_cases(
    version_id: str,
    category: TestCaseCategory | None = Query(default=None),
    severity: SeverityLevel | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> PaginatedResponse[TestCaseResponse]:
    items, total = DatasetService(db, settings).list_cases(
        version_id=version_id,
        actor=current_user,
        category=category,
        severity=severity,
        search=search,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/test-cases/{case_id}", response_model=TestCaseResponse)
def get_test_case(
    case_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> TestCaseResponse:
    return DatasetService(db, settings).get_case(case_id=case_id, actor=current_user)
