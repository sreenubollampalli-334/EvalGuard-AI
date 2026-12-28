"""EvaluatorConfig repository."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.evaluator import EvaluatorConfig


class EvaluatorRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, config_id: str) -> EvaluatorConfig | None:
        return self.db.get(EvaluatorConfig, config_id)

    def next_version_number(self, project_id: str, name: str) -> int:
        stmt = select(func.coalesce(func.max(EvaluatorConfig.version_number), 0)).where(
            EvaluatorConfig.project_id == project_id,
            EvaluatorConfig.name == name,
        )
        return int(self.db.execute(stmt).scalar_one()) + 1

    def create(
        self,
        *,
        project_id: str,
        name: str,
        version_number: int,
        config_json: dict[str, Any],
        sha256: str,
        created_by: str,
    ) -> EvaluatorConfig:
        record = EvaluatorConfig(
            project_id=project_id,
            name=name,
            version_number=version_number,
            config_json=config_json,
            sha256=sha256,
            created_by=created_by,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def list_for_project(
        self,
        *,
        project_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[EvaluatorConfig], int]:
        base = select(EvaluatorConfig).where(EvaluatorConfig.project_id == project_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(
                    EvaluatorConfig.name.asc(),
                    EvaluatorConfig.version_number.desc(),
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total
