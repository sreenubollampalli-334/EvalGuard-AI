"""Project management and RBAC authorization service."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.database.base import utc_now
from app.models.project import Project
from app.models.project_member import ProjectMember, ProjectRole
from app.models.user import User
from app.repositories.project_repository import ProjectRepository
from app.repositories.user_repository import UserRepository
from app.schemas.project import (
    ProjectCreateRequest,
    ProjectMemberAddRequest,
    ProjectMemberResponse,
    ProjectMemberUpdateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
    slugify_name,
)
from app.services.audit_service import AuditService


class ProjectService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.projects = ProjectRepository(db)
        self.users = UserRepository(db)
        self.audit = AuditService(db)

    def _to_project_response(self, project: Project, role: ProjectRole) -> ProjectResponse:
        return ProjectResponse(
            id=project.id,
            owner_id=project.owner_id,
            name=project.name,
            description=project.description,
            slug=project.slug,
            my_role=role,
            archived_at=project.archived_at,
            created_at=project.created_at,
            updated_at=project.updated_at,
        )

    def _to_member_response(self, member: ProjectMember, user: User) -> ProjectMemberResponse:
        return ProjectMemberResponse(
            id=member.id,
            project_id=member.project_id,
            user_id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=member.role,
            created_at=member.created_at,
            updated_at=member.updated_at,
        )

    def require_membership(
        self,
        *,
        project_id: str,
        actor: User,
        allowed_roles: set[ProjectRole] | None = None,
    ) -> tuple[Project, ProjectMember]:
        project = self.projects.get_by_id(project_id)
        if project is None:
            raise NotFoundError("Project not found.", code="project_not_found")
        membership = self.projects.get_membership(project_id, actor.id)
        if membership is None:
            # Return 404 to prevent leaking existence of other users' projects.
            raise NotFoundError("Project not found.", code="project_not_found")
        if allowed_roles is not None and membership.role not in allowed_roles:
            raise ForbiddenError(
                "You do not have permission to perform this action on this project.",
                code="insufficient_project_role",
            )
        return project, membership

    def _ensure_not_archived(self, project: Project) -> None:
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")

    def create_project(self, *, actor: User, payload: ProjectCreateRequest) -> ProjectResponse:
        slug = payload.slug or slugify_name(payload.name)
        if self.projects.get_by_owner_and_slug(actor.id, slug) is not None:
            raise ConflictError(
                "You already have a project with this slug.", code="project_slug_exists"
            )

        try:
            project = self.projects.create(
                owner_id=actor.id,
                name=payload.name,
                description=payload.description,
                slug=slug,
            )
            self.projects.add_member(
                project_id=project.id,
                user_id=actor.id,
                role=ProjectRole.OWNER,
            )
            self.audit.record(
                action="project.created",
                resource_type="project",
                resource_id=project.id,
                actor_id=actor.id,
                project_id=project.id,
                metadata={"slug": project.slug, "name": project.name},
            )
            self.db.commit()
            self.db.refresh(project)
            return self._to_project_response(project, ProjectRole.OWNER)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "You already have a project with this slug.", code="project_slug_exists"
            ) from exc

    def list_projects(
        self,
        *,
        actor: User,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[ProjectResponse], int]:
        rows, total = self.projects.list_for_user(
            user_id=actor.id,
            include_archived=include_archived,
            page=page,
            page_size=page_size,
        )
        return [self._to_project_response(p, r) for p, r in rows], total

    def get_project(self, *, project_id: str, actor: User) -> ProjectResponse:
        project, membership = self.require_membership(project_id=project_id, actor=actor)
        return self._to_project_response(project, membership.role)

    def update_project(
        self,
        *,
        project_id: str,
        actor: User,
        payload: ProjectUpdateRequest,
    ) -> ProjectResponse:
        project, membership = self.require_membership(
            project_id=project_id,
            actor=actor,
            allowed_roles={ProjectRole.OWNER},
        )
        self._ensure_not_archived(project)

        changed_fields: list[str] = []
        if payload.name is not None and payload.name != project.name:
            project.name = payload.name
            changed_fields.append("name")
        if payload.description is not None and payload.description != project.description:
            project.description = payload.description
            changed_fields.append("description")
        elif (
            "description" in payload.model_fields_set
            and payload.description is None
            and project.description is not None
        ):
            project.description = None
            changed_fields.append("description")

        if changed_fields:
            self.audit.record(
                action="project.updated",
                resource_type="project",
                resource_id=project.id,
                actor_id=actor.id,
                project_id=project.id,
                metadata={"changed_fields": changed_fields},
            )
            self.db.commit()
            self.db.refresh(project)
        return self._to_project_response(project, membership.role)

    def archive_project(self, *, project_id: str, actor: User) -> ProjectResponse:
        project, membership = self.require_membership(
            project_id=project_id,
            actor=actor,
            allowed_roles={ProjectRole.OWNER},
        )
        self._ensure_not_archived(project)
        project.archived_at = utc_now()
        self.audit.record(
            action="project.archived",
            resource_type="project",
            resource_id=project.id,
            actor_id=actor.id,
            project_id=project.id,
        )
        self.db.commit()
        self.db.refresh(project)
        return self._to_project_response(project, membership.role)

    def list_members(
        self,
        *,
        project_id: str,
        actor: User,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[ProjectMemberResponse], int]:
        self.require_membership(project_id=project_id, actor=actor)
        rows, total = self.projects.list_members(
            project_id=project_id, page=page, page_size=page_size
        )
        return [self._to_member_response(m, u) for m, u in rows], total

    def add_member(
        self,
        *,
        project_id: str,
        actor: User,
        payload: ProjectMemberAddRequest,
    ) -> ProjectMemberResponse:
        project, _ = self.require_membership(
            project_id=project_id,
            actor=actor,
            allowed_roles={ProjectRole.OWNER},
        )
        self._ensure_not_archived(project)

        target_user = self.users.get_by_email(payload.email)
        if target_user is None or not target_user.is_active:
            raise NotFoundError("Registered user not found.", code="user_not_found")

        existing = self.projects.get_membership(project_id, target_user.id)
        if existing is not None:
            raise ConflictError("User is already a member of this project.", code="member_exists")

        try:
            member = self.projects.add_member(
                project_id=project_id,
                user_id=target_user.id,
                role=payload.role,
            )
            self.audit.record(
                action="project.member_added",
                resource_type="project_member",
                resource_id=member.id,
                actor_id=actor.id,
                project_id=project_id,
                metadata={"member_user_id": target_user.id, "role": payload.role.value},
            )
            self.db.commit()
            self.db.refresh(member)
            return self._to_member_response(member, target_user)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "User is already a member of this project.", code="member_exists"
            ) from exc

    def update_member_role(
        self,
        *,
        project_id: str,
        target_user_id: str,
        actor: User,
        payload: ProjectMemberUpdateRequest,
    ) -> ProjectMemberResponse:
        project, _ = self.require_membership(
            project_id=project_id,
            actor=actor,
            allowed_roles={ProjectRole.OWNER},
        )
        self._ensure_not_archived(project)

        member = self.projects.get_membership(project_id, target_user_id)
        if member is None:
            raise NotFoundError("Project member not found.", code="member_not_found")

        if (
            member.role == ProjectRole.OWNER
            and payload.role != ProjectRole.OWNER
            and self.projects.count_owners(project_id) <= 1
        ):
            raise ConflictError("Project must have at least one OWNER.", code="last_owner_required")

        previous_role = member.role
        member.role = payload.role
        target_user = self.users.get_by_id(target_user_id)
        assert target_user is not None

        self.audit.record(
            action="project.member_role_updated",
            resource_type="project_member",
            resource_id=member.id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={
                "member_user_id": target_user_id,
                "previous_role": previous_role.value,
                "new_role": payload.role.value,
            },
        )
        self.db.commit()
        self.db.refresh(member)
        return self._to_member_response(member, target_user)

    def remove_member(
        self,
        *,
        project_id: str,
        target_user_id: str,
        actor: User,
    ) -> None:
        project, _ = self.require_membership(
            project_id=project_id,
            actor=actor,
            allowed_roles={ProjectRole.OWNER},
        )
        self._ensure_not_archived(project)

        member = self.projects.get_membership(project_id, target_user_id)
        if member is None:
            raise NotFoundError("Project member not found.", code="member_not_found")

        if member.role == ProjectRole.OWNER and self.projects.count_owners(project_id) <= 1:
            raise ConflictError("Project must have at least one OWNER.", code="last_owner_required")

        member_id = member.id
        removed_role = member.role.value
        self.projects.delete_member(member)
        self.audit.record(
            action="project.member_removed",
            resource_type="project_member",
            resource_id=member_id,
            actor_id=actor.id,
            project_id=project_id,
            metadata={"member_user_id": target_user_id, "role": removed_role},
        )
        self.db.commit()
