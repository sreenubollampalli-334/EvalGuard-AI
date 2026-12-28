"""Target and TargetVersion ORM models (Phase 2)."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, utc_now
from app.models.types import UTCDateTime

if TYPE_CHECKING:
    from app.models.project import Project


class TargetType(StrEnum):
    """Supported target application types (registration metadata only in Phase 2)."""

    FIXTURE = "FIXTURE"
    MODEL_API = "MODEL_API"
    FINSIGHT = "FINSIGHT"
    MOCK_AGENT = "MOCK_AGENT"


class Target(Base):
    """Registered target application scoped to a project."""

    __tablename__ = "targets"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_targets_project_id_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    target_type: Mapped[TargetType] = mapped_column(String(32), nullable=False, index=True)
    adapter_key: Mapped[str] = mapped_column(String(64), nullable=False)
    allowed_config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    project: Mapped["Project"] = relationship()
    versions: Mapped[list["TargetVersion"]] = relationship(
        back_populates="target", cascade="all, delete-orphan"
    )


class TargetVersion(Base):
    """Immutable baseline or candidate version metadata for a registered target."""

    __tablename__ = "target_versions"
    __table_args__ = (
        UniqueConstraint("target_id", "version_label", name="uq_target_versions_target_label"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    target_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("targets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_label: Mapped[str] = mapped_column(String(100), nullable=False)
    source_commit: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    model_id: Mapped[str | None] = mapped_column(String(120), nullable=True, default=None)
    prompt_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, default=None)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    target: Mapped["Target"] = relationship(back_populates="versions")
