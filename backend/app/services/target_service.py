"""Target and immutable TargetVersion service."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.canonical import sha256_canonical
from app.core.errors import ConflictError, NotFoundError
from app.database.base import utc_now
from app.models.project_member import ProjectRole
from app.models.target import Target, TargetType, TargetVersion
from app.models.user import User
from app.repositories.target_repository import TargetRepository
from app.schemas.target import (
    TARGET_EXECUTION_STATUS,
    TargetCreateRequest,
    TargetResponse,
    TargetUpdateRequest,
    TargetVersionCreateRequest,
    TargetVersionResponse,
)
from app.services.audit_service import AuditService
from app.services.project_service import ProjectService

WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}
OWNER_ONLY = {ProjectRole.OWNER}


class TargetService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.targets = TargetRepository(db)
        self.projects = ProjectService(db)
        self.audit = AuditService(db)

    def _to_response(self, target: Target) -> TargetResponse:
        target_type = TargetType(target.target_type)
        return TargetResponse(
            id=target.id,
            project_id=target.project_id,
            name=target.name,
            description=target.description,
            target_type=target_type,
            adapter_key=target.adapter_key,
            allowed_config_json=target.allowed_config_json,
            enabled=target.enabled,
            execution_status=TARGET_EXECUTION_STATUS[target_type],
            archived_at=target.archived_at,
            created_at=target.created_at,
            updated_at=target.updated_at,
        )

    def _require_target_access(
        self,
        *,
        target_id: str,
        actor: User,
        allowed_roles: set[ProjectRole] | None = None,
    ) -> Target:
        target = self.targets.get_by_id(target_id)
        if target is None:
            raise NotFoundError("Target not found.", code="target_not_found")
        self.projects.require_membership(
            project_id=target.project_id,
            actor=actor,
            allowed_roles=allowed_roles,
        )
        return target

    def create_target(
        self, *, project_id: str, actor: User, payload: TargetCreateRequest
    ) -> TargetResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")

        if self.targets.get_by_project_and_name(project_id, payload.name) is not None:
            raise ConflictError(
                "A target with this name already exists in this project.",
                code="target_name_exists",
            )

        try:
            target = self.targets.create(
                project_id=project_id,
                name=payload.name,
                description=payload.description,
                target_type=payload.target_type,
                adapter_key=payload.adapter_key,
                allowed_config_json=payload.allowed_config_json,
                enabled=payload.enabled,
            )
            self.audit.record(
                action="target.created",
                resource_type="target",
                resource_id=target.id,
                actor_id=actor.id,
                project_id=project_id,
                metadata={
                    "name": target.name,
                    "target_type": payload.target_type.value,
                    "adapter_key": target.adapter_key,
                },
            )
            self.db.commit()
            self.db.refresh(target)
            return self._to_response(target)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "A target with this name already exists in this project.",
                code="target_name_exists",
            ) from exc

    def list_targets(
        self,
        *,
        project_id: str,
        actor: User,
        include_archived: bool = False,
        target_type: TargetType | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[TargetResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        rows, total = self.targets.list_for_project(
            project_id=project_id,
            include_archived=include_archived,
            target_type=target_type,
            page=page,
            page_size=page_size,
        )
        return [self._to_response(t) for t in rows], total

    def get_target(self, *, target_id: str, actor: User) -> TargetResponse:
        target = self._require_target_access(target_id=target_id, actor=actor)
        return self._to_response(target)

    def update_target(
        self, *, target_id: str, actor: User, payload: TargetUpdateRequest
    ) -> TargetResponse:
        target = self._require_target_access(
            target_id=target_id, actor=actor, allowed_roles=OWNER_ONLY
        )
        project, _ = self.projects.require_membership(
            project_id=target.project_id, actor=actor, allowed_roles=OWNER_ONLY
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")
        if target.archived_at is not None:
            raise ConflictError("Archived targets cannot be modified.", code="target_archived")

        changed: list[str] = []
        if payload.name is not None and payload.name != target.name:
            existing = self.targets.get_by_project_and_name(target.project_id, payload.name)
            if existing is not None and existing.id != target.id:
                raise ConflictError(
                    "A target with this name already exists in this project.",
                    code="target_name_exists",
                )
            target.name = payload.name
            changed.append("name")
        if "description" in payload.model_fields_set and payload.description != target.description:
            target.description = payload.description
            changed.append("description")
        if payload.allowed_config_json is not None:
            target.allowed_config_json = payload.allowed_config_json
            changed.append("allowed_config_json")
        if payload.enabled is not None and payload.enabled != target.enabled:
            target.enabled = payload.enabled
            changed.append("enabled")

        if changed:
            self.audit.record(
                action="target.updated",
                resource_type="target",
                resource_id=target.id,
                actor_id=actor.id,
                project_id=target.project_id,
                metadata={"changed_fields": changed},
            )
            self.db.commit()
            self.db.refresh(target)
        return self._to_response(target)

    def archive_target(self, *, target_id: str, actor: User) -> TargetResponse:
        target = self._require_target_access(
            target_id=target_id, actor=actor, allowed_roles=OWNER_ONLY
        )
        project, _ = self.projects.require_membership(
            project_id=target.project_id, actor=actor, allowed_roles=OWNER_ONLY
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")
        if target.archived_at is not None:
            raise ConflictError("Target is already archived.", code="target_archived")
        target.archived_at = utc_now()
        target.enabled = False
        self.audit.record(
            action="target.archived",
            resource_type="target",
            resource_id=target.id,
            actor_id=actor.id,
            project_id=target.project_id,
        )
        self.db.commit()
        self.db.refresh(target)
        return self._to_response(target)

    def create_version(
        self, *, target_id: str, actor: User, payload: TargetVersionCreateRequest
    ) -> TargetVersionResponse:
        target = self._require_target_access(
            target_id=target_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        project, _ = self.projects.require_membership(
            project_id=target.project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")
        if target.archived_at is not None:
            raise ConflictError("Archived targets cannot be modified.", code="target_archived")

        if self.targets.get_version_by_label(target_id, payload.version_label) is not None:
            raise ConflictError(
                "A version with this label already exists for this target.",
                code="target_version_exists",
            )

        config_hash = sha256_canonical(payload.config_json)
        try:
            version: TargetVersion = self.targets.create_version(
                target_id=target_id,
                version_label=payload.version_label,
                source_commit=payload.source_commit,
                model_id=payload.model_id,
                prompt_hash=payload.prompt_hash,
                config_json=payload.config_json,
                config_hash=config_hash,
                created_by=actor.id,
            )
            self.audit.record(
                action="target_version.created",
                resource_type="target_version",
                resource_id=version.id,
                actor_id=actor.id,
                project_id=target.project_id,
                metadata={
                    "target_id": target_id,
                    "version_label": version.version_label,
                    "config_hash": config_hash,
                },
            )
            self.db.commit()
            self.db.refresh(version)
            return TargetVersionResponse.model_validate(version)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "A version with this label already exists for this target.",
                code="target_version_exists",
            ) from exc

    def list_versions(
        self, *, target_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[TargetVersionResponse], int]:
        self._require_target_access(target_id=target_id, actor=actor)
        rows, total = self.targets.list_versions(
            target_id=target_id, page=page, page_size=page_size
        )
        return [TargetVersionResponse.model_validate(v) for v in rows], total

    def get_version(self, *, version_id: str, actor: User) -> TargetVersionResponse:
        version = self.targets.get_version_by_id(version_id)
        if version is None:
            raise NotFoundError("Target version not found.", code="target_version_not_found")
        self._require_target_access(target_id=version.target_id, actor=actor)
        return TargetVersionResponse.model_validate(version)
