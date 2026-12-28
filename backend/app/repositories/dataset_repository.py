"""Dataset, DatasetVersion, and TestCase repository."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.dataset import (
    Dataset,
    DatasetVersion,
    SeverityLevel,
    TestCase,
    TestCaseCategory,
)


class DatasetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, dataset_id: str) -> Dataset | None:
        return self.db.get(Dataset, dataset_id)

    def get_by_id_for_update(self, dataset_id: str) -> Dataset | None:
        stmt = select(Dataset).where(Dataset.id == dataset_id).with_for_update()
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_project_and_name(self, project_id: str, name: str) -> Dataset | None:
        stmt = select(Dataset).where(Dataset.project_id == project_id, Dataset.name == name)
        return self.db.execute(stmt).scalar_one_or_none()

    def create(
        self,
        *,
        project_id: str,
        name: str,
        description: str | None,
        created_by: str,
    ) -> Dataset:
        dataset = Dataset(
            project_id=project_id,
            name=name,
            description=description,
            created_by=created_by,
        )
        self.db.add(dataset)
        self.db.flush()
        return dataset

    def list_for_project(
        self,
        *,
        project_id: str,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Dataset], int]:
        base = select(Dataset).where(Dataset.project_id == project_id)
        if not include_archived:
            base = base.where(Dataset.archived_at.is_(None))
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(Dataset.created_at.desc(), Dataset.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def next_version_number(self, dataset_id: str) -> int:
        # Locking read ensures MySQL InnoDB REPEATABLE READ sees latest committed version number.
        stmt = (
            select(DatasetVersion.version_number)
            .where(DatasetVersion.dataset_id == dataset_id)
            .order_by(DatasetVersion.version_number.desc())
            .limit(1)
            .with_for_update()
        )
        latest = self.db.execute(stmt).scalar_one_or_none()
        return (int(latest) if latest is not None else 0) + 1

    def create_version(
        self,
        *,
        dataset_id: str,
        version_number: int,
        sha256: str,
        case_count: int,
        label: str | None,
        created_by: str,
    ) -> DatasetVersion:
        version = DatasetVersion(
            dataset_id=dataset_id,
            version_number=version_number,
            sha256=sha256,
            case_count=case_count,
            label=label,
            created_by=created_by,
        )
        self.db.add(version)
        self.db.flush()
        return version

    def get_version_by_id(self, version_id: str) -> DatasetVersion | None:
        return self.db.get(DatasetVersion, version_id)

    def list_versions(
        self,
        *,
        dataset_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DatasetVersion], int]:
        base = select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(DatasetVersion.version_number.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def add_test_cases(self, cases: list[TestCase]) -> None:
        self.db.add_all(cases)
        self.db.flush()

    def get_case_by_id(self, case_id: str) -> TestCase | None:
        return self.db.get(TestCase, case_id)

    def list_cases(
        self,
        *,
        dataset_version_id: str,
        category: TestCaseCategory | None = None,
        severity: SeverityLevel | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[TestCase], int]:
        base = select(TestCase).where(TestCase.dataset_version_id == dataset_version_id)
        if category is not None:
            base = base.where(TestCase.category == category)
        if severity is not None:
            base = base.where(TestCase.severity == severity)
        if search:
            like = f"%{search.strip()}%"
            base = base.where(TestCase.case_key.ilike(like))
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(TestCase.case_key.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total
