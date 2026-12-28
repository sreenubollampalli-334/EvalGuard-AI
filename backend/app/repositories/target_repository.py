"""Target and TargetVersion repository."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.target import Target, TargetType, TargetVersion


class TargetRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, target_id: str) -> Target | None:
        return self.db.get(Target, target_id)

    def get_by_project_and_name(self, project_id: str, name: str) -> Target | None:
        stmt = select(Target).where(Target.project_id == project_id, Target.name == name)
        return self.db.execute(stmt).scalar_one_or_none()

    def create(
        self,
        *,
        project_id: str,
        name: str,
        description: str | None,
        target_type: TargetType,
        adapter_key: str,
        allowed_config_json: dict[str, Any],
        enabled: bool,
    ) -> Target:
        target = Target(
            project_id=project_id,
            name=name,
            description=description,
            target_type=target_type,
            adapter_key=adapter_key,
            allowed_config_json=allowed_config_json,
            enabled=enabled,
        )
        self.db.add(target)
        self.db.flush()
        return target

    def list_for_project(
        self,
        *,
        project_id: str,
        include_archived: bool = False,
        target_type: TargetType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Target], int]:
        base = select(Target).where(Target.project_id == project_id)
        if not include_archived:
            base = base.where(Target.archived_at.is_(None))
        if target_type is not None:
            base = base.where(Target.target_type == target_type)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(Target.created_at.desc(), Target.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total

    def get_version_by_id(self, version_id: str) -> TargetVersion | None:
        return self.db.get(TargetVersion, version_id)

    def get_version_by_label(self, target_id: str, version_label: str) -> TargetVersion | None:
        stmt = select(TargetVersion).where(
            TargetVersion.target_id == target_id,
            TargetVersion.version_label == version_label,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def create_version(
        self,
        *,
        target_id: str,
        version_label: str,
        source_commit: str | None,
        model_id: str | None,
        prompt_hash: str | None,
        config_json: dict[str, Any],
        config_hash: str,
        created_by: str,
    ) -> TargetVersion:
        version = TargetVersion(
            target_id=target_id,
            version_label=version_label,
            source_commit=source_commit,
            model_id=model_id,
            prompt_hash=prompt_hash,
            config_json=config_json,
            config_hash=config_hash,
            created_by=created_by,
        )
        self.db.add(version)
        self.db.flush()
        return version

    def list_versions(
        self,
        *,
        target_id: str,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[TargetVersion], int]:
        base = select(TargetVersion).where(TargetVersion.target_id == target_id)
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = (
            self.db.execute(
                base.order_by(TargetVersion.created_at.desc(), TargetVersion.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
            .scalars()
            .all()
        )
        return list(rows), total
