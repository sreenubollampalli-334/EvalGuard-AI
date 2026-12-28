"""Dataset, DatasetVersion, and TestCase ORM models (Phase 2)."""

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, utc_now
from app.models.types import UTCDateTime


class TestCaseCategory(StrEnum):
    """Supported evaluation test case categories."""

    NUMERIC_CORRECTNESS = "NUMERIC_CORRECTNESS"
    EXACT_MATCH = "EXACT_MATCH"
    STRUCTURED_OUTPUT = "STRUCTURED_OUTPUT"
    CITATION_VALIDITY = "CITATION_VALIDITY"
    RAG_GROUNDING = "RAG_GROUNDING"
    TOOL_BEHAVIOR = "TOOL_BEHAVIOR"
    BUSINESS_POLICY = "BUSINESS_POLICY"
    MULTI_TURN = "MULTI_TURN"
    RELIABILITY = "RELIABILITY"
    AMBIGUITY = "AMBIGUITY"
    CONTROLLED_SAFETY = "CONTROLLED_SAFETY"


class SeverityLevel(StrEnum):
    """Test case failure severity levels."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Dataset(Base):
    """Logical evaluation dataset collection scoped to a project."""

    __tablename__ = "datasets"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_datasets_project_id_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    archived_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, default=None)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    versions: Mapped[list["DatasetVersion"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )


class DatasetVersion(Base):
    """Immutable snapshot of validated test cases belonging to a Dataset."""

    __tablename__ = "dataset_versions"
    __table_args__ = (
        UniqueConstraint(
            "dataset_id", "version_number", name="uq_dataset_versions_dataset_version_num"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    dataset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    case_count: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True, default=None)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    dataset: Mapped["Dataset"] = relationship(back_populates="versions")
    cases: Mapped[list["TestCase"]] = relationship(
        back_populates="dataset_version", cascade="all, delete-orphan"
    )


class TestCase(Base):
    """Immutable test case belonging to a frozen DatasetVersion."""

    __tablename__ = "test_cases"
    __table_args__ = (
        UniqueConstraint("dataset_version_id", "case_key", name="uq_test_cases_version_case_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    dataset_version_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("dataset_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_key: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[TestCaseCategory] = mapped_column(String(40), nullable=False, index=True)
    input_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    expectation_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    severity: Mapped[SeverityLevel] = mapped_column(String(16), nullable=False, index=True)
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    provenance: Mapped[str | None] = mapped_column(String(500), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)

    dataset_version: Mapped["DatasetVersion"] = relationship(back_populates="cases")
