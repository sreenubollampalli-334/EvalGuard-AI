"""Project and ProjectMember repository."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project_member import ProjectMember, ProjectRole
from app.models.user import User


class ProjectRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, project_id: str) -> Project | None:
        return self.db.get(Project, project_id)

    def get_by_owner_and_slug(self, owner_id: str, slug: str) -> Project | None:
        stmt = select(Project).where(Project.owner_id == owner_id, Project.slug == slug)
        return self.db.execute(stmt).scalar_one_or_none()

    def create(
        self,
        *,
        owner_id: str,
        name: str,
        description: str | None,
        slug: str,
    ) -> Project:
        project = Project(
            owner_id=owner_id,
            name=name,
            description=description,
            slug=slug,
        )
        self.db.add(project)
        self.db.flush()
        return project

    def list_for_user(
        self,
        *,
        user_id: str,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[tuple[Project, ProjectRole]], int]:
        base = (
            select(Project, ProjectMember.role)
            .join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user_id)
        )
        if not include_archived:
            base = base.where(Project.archived_at.is_(None))

        total_stmt = select(func.count()).select_from(base.subquery())
        total = int(self.db.execute(total_stmt).scalar_one())

        rows = self.db.execute(
            base.order_by(Project.created_at.desc(), Project.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return [(row[0], row[1]) for row in rows], total

    def get_membership(self, project_id: str, user_id: str) -> ProjectMember | None:
        stmt = select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def add_member(self, *, project_id: str, user_id: str, role: ProjectRole) -> ProjectMember:
        member = ProjectMember(project_id=project_id, user_id=user_id, role=role)
        self.db.add(member)
        self.db.flush()
        return member

    def list_members(
        self,
        *,
        project_id: str,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[tuple[ProjectMember, User]], int]:
        base = (
            select(ProjectMember, User)
            .join(User, User.id == ProjectMember.user_id)
            .where(ProjectMember.project_id == project_id)
        )
        total = int(self.db.execute(select(func.count()).select_from(base.subquery())).scalar_one())
        rows = self.db.execute(
            base.order_by(ProjectMember.created_at.asc(), ProjectMember.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        return [(row[0], row[1]) for row in rows], total

    def count_owners(self, project_id: str) -> int:
        stmt = select(func.count()).where(
            ProjectMember.project_id == project_id,
            ProjectMember.role == ProjectRole.OWNER,
        )
        return int(self.db.execute(stmt).scalar_one())

    def delete_member(self, member: ProjectMember) -> None:
        self.db.delete(member)
        self.db.flush()
