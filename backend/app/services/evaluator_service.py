"""Immutable declarative EvaluatorConfig service."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.canonical import sha256_canonical
from app.core.errors import ConflictError, NotFoundError
from app.models.project_member import ProjectRole
from app.models.user import User
from app.repositories.evaluator_repository import EvaluatorRepository
from app.schemas.evaluator import EvaluatorConfigCreateRequest, EvaluatorConfigResponse
from app.services.audit_service import AuditService
from app.services.project_service import ProjectService

WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}


class EvaluatorService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.evaluators = EvaluatorRepository(db)
        self.projects = ProjectService(db)
        self.audit = AuditService(db)

    def create_config(
        self,
        *,
        project_id: str,
        actor: User,
        payload: EvaluatorConfigCreateRequest,
    ) -> EvaluatorConfigResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")

        config_json = {
            "description": payload.description,
            "rules": [r.model_dump(mode="json") for r in payload.rules],
        }
        digest = sha256_canonical(config_json)

        try:
            version_number = self.evaluators.next_version_number(project_id, payload.name)
            record = self.evaluators.create(
                project_id=project_id,
                name=payload.name,
                version_number=version_number,
                config_json=config_json,
                sha256=digest,
                created_by=actor.id,
            )
            self.audit.record(
                action="evaluator_config.created",
                resource_type="evaluator_config",
                resource_id=record.id,
                actor_id=actor.id,
                project_id=project_id,
                metadata={
                    "name": record.name,
                    "version_number": record.version_number,
                    "rule_count": len(payload.rules),
                    "sha256": digest,
                },
            )
            self.db.commit()
            self.db.refresh(record)
            return EvaluatorConfigResponse.model_validate(record)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "Could not register evaluator config due to a concurrent version conflict.",
                code="evaluator_version_conflict",
            ) from exc

    def list_configs(
        self, *, project_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[EvaluatorConfigResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        rows, total = self.evaluators.list_for_project(
            project_id=project_id, page=page, page_size=page_size
        )
        return [EvaluatorConfigResponse.model_validate(r) for r in rows], total

    def get_config(self, *, config_id: str, actor: User) -> EvaluatorConfigResponse:
        record = self.evaluators.get_by_id(config_id)
        if record is None:
            raise NotFoundError("Evaluator config not found.", code="evaluator_config_not_found")
        self.projects.require_membership(project_id=record.project_id, actor=actor)
        return EvaluatorConfigResponse.model_validate(record)
