"""Dataset, immutable DatasetVersion, JSONL/CSV import, and TestCase service."""

import csv
import io
import json
from typing import Any

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.database.base import utc_now
from app.models.dataset import (
    Dataset,
    DatasetVersion,
    SeverityLevel,
    TestCase,
    TestCaseCategory,
)
from app.models.project_member import ProjectRole
from app.models.user import User
from app.repositories.dataset_repository import DatasetRepository
from app.schemas.dataset import (
    DatasetCreateRequest,
    DatasetImportPreviewResponse,
    DatasetResponse,
    DatasetUpdateRequest,
    DatasetVersionCreateRequest,
    DatasetVersionResponse,
    ImportRowError,
    TestCaseDraft,
    TestCaseResponse,
    compute_dataset_version_hash,
)
from app.services.audit_service import AuditService
from app.services.project_service import ProjectService

WRITE_ROLES = {ProjectRole.OWNER, ProjectRole.DEVELOPER}
OWNER_ONLY = {ProjectRole.OWNER}
REQUIRED_CSV_COLUMNS = frozenset(
    {"case_key", "category", "severity", "input_json", "expectation_json"}
)


class DatasetService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.datasets = DatasetRepository(db)
        self.projects = ProjectService(db)
        self.audit = AuditService(db)

    def _require_dataset_access(
        self,
        *,
        dataset_id: str,
        actor: User,
        allowed_roles: set[ProjectRole] | None = None,
    ) -> Dataset:
        dataset = self.datasets.get_by_id(dataset_id)
        if dataset is None:
            raise NotFoundError("Dataset not found.", code="dataset_not_found")
        self.projects.require_membership(
            project_id=dataset.project_id,
            actor=actor,
            allowed_roles=allowed_roles,
        )
        return dataset

    def _check_not_archived(
        self, *, dataset: Dataset, actor: User, allowed_roles: set[ProjectRole]
    ) -> None:
        project, _ = self.projects.require_membership(
            project_id=dataset.project_id, actor=actor, allowed_roles=allowed_roles
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")
        if dataset.archived_at is not None:
            raise ConflictError("Archived datasets cannot be modified.", code="dataset_archived")

    def create_dataset(
        self, *, project_id: str, actor: User, payload: DatasetCreateRequest
    ) -> DatasetResponse:
        project, _ = self.projects.require_membership(
            project_id=project_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        if project.archived_at is not None:
            raise ConflictError("Archived projects cannot be modified.", code="project_archived")

        if self.datasets.get_by_project_and_name(project_id, payload.name) is not None:
            raise ConflictError(
                "A dataset with this name already exists in this project.",
                code="dataset_name_exists",
            )

        try:
            dataset = self.datasets.create(
                project_id=project_id,
                name=payload.name,
                description=payload.description,
                created_by=actor.id,
            )
            self.audit.record(
                action="dataset.created",
                resource_type="dataset",
                resource_id=dataset.id,
                actor_id=actor.id,
                project_id=project_id,
                metadata={"name": dataset.name},
            )
            self.db.commit()
            self.db.refresh(dataset)
            return DatasetResponse.model_validate(dataset)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "A dataset with this name already exists in this project.",
                code="dataset_name_exists",
            ) from exc

    def list_datasets(
        self,
        *,
        project_id: str,
        actor: User,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DatasetResponse], int]:
        self.projects.require_membership(project_id=project_id, actor=actor)
        rows, total = self.datasets.list_for_project(
            project_id=project_id,
            include_archived=include_archived,
            page=page,
            page_size=page_size,
        )
        return [DatasetResponse.model_validate(d) for d in rows], total

    def get_dataset(self, *, dataset_id: str, actor: User) -> DatasetResponse:
        dataset = self._require_dataset_access(dataset_id=dataset_id, actor=actor)
        return DatasetResponse.model_validate(dataset)

    def update_dataset(
        self, *, dataset_id: str, actor: User, payload: DatasetUpdateRequest
    ) -> DatasetResponse:
        dataset = self._require_dataset_access(
            dataset_id=dataset_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        self._check_not_archived(dataset=dataset, actor=actor, allowed_roles=WRITE_ROLES)

        changed: list[str] = []
        if payload.name is not None and payload.name != dataset.name:
            existing = self.datasets.get_by_project_and_name(dataset.project_id, payload.name)
            if existing is not None and existing.id != dataset.id:
                raise ConflictError(
                    "A dataset with this name already exists in this project.",
                    code="dataset_name_exists",
                )
            dataset.name = payload.name
            changed.append("name")
        if "description" in payload.model_fields_set and payload.description != dataset.description:
            dataset.description = payload.description
            changed.append("description")

        if changed:
            self.audit.record(
                action="dataset.updated",
                resource_type="dataset",
                resource_id=dataset.id,
                actor_id=actor.id,
                project_id=dataset.project_id,
                metadata={"changed_fields": changed},
            )
            self.db.commit()
            self.db.refresh(dataset)
        return DatasetResponse.model_validate(dataset)

    def archive_dataset(self, *, dataset_id: str, actor: User) -> DatasetResponse:
        dataset = self._require_dataset_access(
            dataset_id=dataset_id, actor=actor, allowed_roles=OWNER_ONLY
        )
        self._check_not_archived(dataset=dataset, actor=actor, allowed_roles=OWNER_ONLY)
        dataset.archived_at = utc_now()
        self.audit.record(
            action="dataset.archived",
            resource_type="dataset",
            resource_id=dataset.id,
            actor_id=actor.id,
            project_id=dataset.project_id,
        )
        self.db.commit()
        self.db.refresh(dataset)
        return DatasetResponse.model_validate(dataset)

    def _validate_field_sizes(self, raw: dict[str, Any], row_number: int) -> list[ImportRowError]:
        errors: list[ImportRowError] = []
        for field_name in ("input_json", "expectation_json"):
            val = raw.get(field_name)
            if val is not None:
                serialized = json.dumps(val, ensure_ascii=False)
                if len(serialized) > self.settings.IMPORT_MAX_JSON_CHARS:
                    errors.append(
                        ImportRowError(
                            row_number=row_number,
                            case_key=str(raw.get("case_key") or "") or None,
                            message=(
                                f"{field_name} exceeds maximum length of "
                                f"{self.settings.IMPORT_MAX_JSON_CHARS} characters."
                            ),
                        )
                    )
        for text_field in ("case_key", "provenance"):
            val = raw.get(text_field)
            if isinstance(val, str) and len(val) > self.settings.IMPORT_MAX_FIELD_CHARS:
                errors.append(
                    ImportRowError(
                        row_number=row_number,
                        message=(
                            f"{text_field} exceeds maximum length of "
                            f"{self.settings.IMPORT_MAX_FIELD_CHARS} characters."
                        ),
                    )
                )
        return errors

    def _parse_json_strict(self, text: str) -> Any:
        def _reject_constants(val: str) -> Any:
            raise ValueError(f"Non-finite numeric literal '{val}' is not allowed.")

        return json.loads(text, parse_constant=_reject_constants)

    def parse_import(self, *, fmt: str, content: str) -> DatasetImportPreviewResponse:
        """Parse and validate untrusted JSONL/CSV content without writing to the database."""
        normalized_fmt = fmt.strip().lower()
        if normalized_fmt not in {"jsonl", "csv"}:
            raise BadRequestError(
                "Only 'jsonl' and 'csv' formats are supported.", code="unsupported_format"
            )

        raw_bytes = len(content.encode("utf-8"))
        if raw_bytes > self.settings.IMPORT_MAX_FILE_BYTES:
            raise BadRequestError(
                f"Import content exceeds maximum size of {self.settings.IMPORT_MAX_FILE_BYTES} bytes.",
                code="import_too_large",
            )

        errors: list[ImportRowError] = []
        valid_cases: list[TestCaseDraft] = []
        seen_keys: set[str] = set()
        total_rows = 0

        def _process_row(row_number: int, obj: Any) -> None:
            if not isinstance(obj, dict):
                errors.append(
                    ImportRowError(row_number=row_number, message="Each row must be a JSON object.")
                )
                return

            size_errors = self._validate_field_sizes(obj, row_number)
            if size_errors:
                errors.extend(size_errors)
                return

            try:
                draft = TestCaseDraft.model_validate(obj)
            except (ValidationError, ValueError) as exc:
                msg = str(exc)
                if isinstance(exc, ValidationError):
                    msg = "; ".join(
                        f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
                    )
                errors.append(
                    ImportRowError(
                        row_number=row_number,
                        case_key=str(obj.get("case_key") or "") or None,
                        message=msg[:500],
                    )
                )
                return

            if draft.case_key in seen_keys:
                errors.append(
                    ImportRowError(
                        row_number=row_number,
                        case_key=draft.case_key,
                        message=f"Duplicate case_key '{draft.case_key}'.",
                    )
                )
                return

            seen_keys.add(draft.case_key)
            valid_cases.append(draft)

        if normalized_fmt == "jsonl":
            lines = content.splitlines()
            for idx, line in enumerate(lines, start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                total_rows += 1
                if total_rows > self.settings.IMPORT_MAX_ROWS:
                    errors.append(
                        ImportRowError(
                            row_number=idx,
                            message=f"Import exceeds maximum row limit of {self.settings.IMPORT_MAX_ROWS}.",
                        )
                    )
                    break
                try:
                    parsed = self._parse_json_strict(stripped)
                except (json.JSONDecodeError, ValueError) as exc:
                    errors.append(ImportRowError(row_number=idx, message=f"Malformed JSONL: {exc}"))
                    continue
                _process_row(idx, parsed)
        else:
            reader = csv.DictReader(io.StringIO(content))
            headers = set(reader.fieldnames or [])
            missing = REQUIRED_CSV_COLUMNS - headers
            if missing:
                return DatasetImportPreviewResponse(
                    format="csv",
                    valid=False,
                    total_rows=0,
                    valid_case_count=0,
                    errors=[
                        ImportRowError(
                            row_number=1,
                            message=f"Missing required CSV columns: {sorted(missing)}.",
                        )
                    ],
                )
            for idx, row in enumerate(reader, start=2):
                total_rows += 1
                if total_rows > self.settings.IMPORT_MAX_ROWS:
                    errors.append(
                        ImportRowError(
                            row_number=idx,
                            message=f"Import exceeds maximum row limit of {self.settings.IMPORT_MAX_ROWS}.",
                        )
                    )
                    break
                try:
                    input_json = self._parse_json_strict(row.get("input_json") or "")
                    expectation_json = self._parse_json_strict(row.get("expectation_json") or "")
                    tags_raw = (row.get("tags") or "").strip()
                    if tags_raw.startswith("["):
                        tags = self._parse_json_strict(tags_raw)
                    else:
                        tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
                except (json.JSONDecodeError, ValueError) as exc:
                    errors.append(
                        ImportRowError(
                            row_number=idx,
                            case_key=(row.get("case_key") or "").strip() or None,
                            message=f"Invalid JSON column in CSV: {exc}",
                        )
                    )
                    continue

                _process_row(
                    idx,
                    {
                        "case_key": row.get("case_key") or "",
                        "category": (row.get("category") or "").strip(),
                        "severity": (row.get("severity") or "").strip(),
                        "input_json": input_json,
                        "expectation_json": expectation_json,
                        "tags": tags,
                        "provenance": (row.get("provenance") or "").strip() or None,
                    },
                )

        if total_rows == 0 and not errors:
            errors.append(
                ImportRowError(row_number=0, message="Import file contains no test case rows.")
            )
        if len(valid_cases) > self.settings.IMPORT_MAX_CASES:
            errors.append(
                ImportRowError(
                    row_number=0,
                    message=f"Import exceeds maximum test case limit of {self.settings.IMPORT_MAX_CASES}.",
                )
            )

        is_valid = len(errors) == 0 and len(valid_cases) > 0
        sha = compute_dataset_version_hash(valid_cases) if is_valid else None
        return DatasetImportPreviewResponse(
            format=normalized_fmt,
            valid=is_valid,
            total_rows=total_rows,
            valid_case_count=len(valid_cases),
            computed_sha256=sha,
            errors=errors,
            preview_cases=valid_cases[:50],
        )

    def preview_import(
        self, *, dataset_id: str, actor: User, fmt: str, content: str
    ) -> DatasetImportPreviewResponse:
        self._require_dataset_access(dataset_id=dataset_id, actor=actor, allowed_roles=WRITE_ROLES)
        return self.parse_import(fmt=fmt, content=content)

    def _create_snapshot_atomic(
        self,
        *,
        dataset_id: str,
        actor: User,
        cases: list[TestCaseDraft],
        label: str | None,
    ) -> DatasetVersionResponse:
        if not cases:
            raise BadRequestError(
                "A dataset snapshot requires at least one test case.", code="empty_snapshot"
            )
        if len(cases) > self.settings.IMPORT_MAX_CASES:
            raise BadRequestError(
                f"Snapshot exceeds maximum test case limit of {self.settings.IMPORT_MAX_CASES}.",
                code="too_many_cases",
            )

        # Validate duplicate keys before DB writes.
        seen: set[str] = set()
        for case in cases:
            if case.case_key in seen:
                raise ConflictError(
                    f"Duplicate case_key '{case.case_key}' in snapshot.",
                    code="duplicate_case_key",
                )
            seen.add(case.case_key)

        snapshot_sha = compute_dataset_version_hash(cases)

        try:
            # Lock parent dataset row on MySQL InnoDB to serialize version_number allocation.
            locked = self.datasets.get_by_id_for_update(dataset_id)
            if locked is None:
                raise NotFoundError("Dataset not found.", code="dataset_not_found")
            self._check_not_archived(dataset=locked, actor=actor, allowed_roles=WRITE_ROLES)

            next_ver = self.datasets.next_version_number(dataset_id)
            version = self.datasets.create_version(
                dataset_id=dataset_id,
                version_number=next_ver,
                sha256=snapshot_sha,
                case_count=len(cases),
                label=label.strip() if label else None,
                created_by=actor.id,
            )
            models = [
                TestCase(
                    dataset_version_id=version.id,
                    case_key=case.case_key,
                    category=case.category,
                    input_json=case.input_json,
                    expectation_json=case.expectation_json,
                    severity=case.severity,
                    tags=case.tags,
                    provenance=case.provenance,
                )
                for case in sorted(cases, key=lambda c: c.case_key)
            ]
            self.datasets.add_test_cases(models)
            self.audit.record(
                action="dataset_version.created",
                resource_type="dataset_version",
                resource_id=version.id,
                actor_id=actor.id,
                project_id=locked.project_id,
                metadata={
                    "dataset_id": dataset_id,
                    "version_number": version.version_number,
                    "case_count": version.case_count,
                    "sha256": version.sha256,
                },
            )
            self.db.commit()
            self.db.refresh(version)
            return DatasetVersionResponse.model_validate(version)
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(
                "Could not publish dataset snapshot due to a concurrent version conflict.",
                code="dataset_version_conflict",
            ) from exc
        except Exception:
            self.db.rollback()
            raise

    def create_version(
        self, *, dataset_id: str, actor: User, payload: DatasetVersionCreateRequest
    ) -> DatasetVersionResponse:
        # Lock parent dataset row first so RBAC & version allocation share one fresh tx snapshot.
        return self._create_snapshot_atomic(
            dataset_id=dataset_id, actor=actor, cases=payload.cases, label=payload.label
        )

    def import_and_publish(
        self, *, dataset_id: str, actor: User, fmt: str, content: str, label: str | None
    ) -> DatasetVersionResponse:
        dataset = self._require_dataset_access(
            dataset_id=dataset_id, actor=actor, allowed_roles=WRITE_ROLES
        )
        self._check_not_archived(dataset=dataset, actor=actor, allowed_roles=WRITE_ROLES)
        preview = self.parse_import(fmt=fmt, content=content)
        if not preview.valid:
            first_err = preview.errors[0].message if preview.errors else "Invalid import."
            raise BadRequestError(
                f"Import validation failed with {len(preview.errors)} error(s): {first_err}",
                code="import_validation_failed",
            )
        # Re-parse full case list (preview truncates display to 50)
        full_cases = self._collect_all_valid_cases(fmt=fmt, content=content)
        return self._create_snapshot_atomic(
            dataset_id=dataset_id, actor=actor, cases=full_cases, label=label
        )

    def _collect_all_valid_cases(self, *, fmt: str, content: str) -> list[TestCaseDraft]:
        normalized_fmt = fmt.strip().lower()
        cases: list[TestCaseDraft] = []
        if normalized_fmt == "jsonl":
            for line in content.splitlines():
                stripped = line.strip()
                if stripped:
                    cases.append(TestCaseDraft.model_validate(self._parse_json_strict(stripped)))
        else:
            reader = csv.DictReader(io.StringIO(content))
            for row in reader:
                tags_raw = (row.get("tags") or "").strip()
                tags = (
                    self._parse_json_strict(tags_raw)
                    if tags_raw.startswith("[")
                    else [t.strip() for t in tags_raw.split(",") if t.strip()]
                )
                cases.append(
                    TestCaseDraft.model_validate(
                        {
                            "case_key": row.get("case_key") or "",
                            "category": (row.get("category") or "").strip(),
                            "severity": (row.get("severity") or "").strip(),
                            "input_json": self._parse_json_strict(row.get("input_json") or ""),
                            "expectation_json": self._parse_json_strict(
                                row.get("expectation_json") or ""
                            ),
                            "tags": tags,
                            "provenance": (row.get("provenance") or "").strip() or None,
                        }
                    )
                )
        return cases

    def list_versions(
        self, *, dataset_id: str, actor: User, page: int = 1, page_size: int = 20
    ) -> tuple[list[DatasetVersionResponse], int]:
        self._require_dataset_access(dataset_id=dataset_id, actor=actor)
        rows, total = self.datasets.list_versions(
            dataset_id=dataset_id, page=page, page_size=page_size
        )
        return [DatasetVersionResponse.model_validate(v) for v in rows], total

    def get_version(self, *, version_id: str, actor: User) -> DatasetVersionResponse:
        version: DatasetVersion | None = self.datasets.get_version_by_id(version_id)
        if version is None:
            raise NotFoundError("Dataset version not found.", code="dataset_version_not_found")
        self._require_dataset_access(dataset_id=version.dataset_id, actor=actor)
        return DatasetVersionResponse.model_validate(version)

    def list_cases(
        self,
        *,
        version_id: str,
        actor: User,
        category: TestCaseCategory | None = None,
        severity: SeverityLevel | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[TestCaseResponse], int]:
        self.get_version(version_id=version_id, actor=actor)
        rows, total = self.datasets.list_cases(
            dataset_version_id=version_id,
            category=category,
            severity=severity,
            search=search,
            page=page,
            page_size=page_size,
        )
        return [TestCaseResponse.model_validate(c) for c in rows], total

    def get_case(self, *, case_id: str, actor: User) -> TestCaseResponse:
        case = self.datasets.get_case_by_id(case_id)
        if case is None:
            raise NotFoundError("Test case not found.", code="test_case_not_found")
        self.get_version(version_id=case.dataset_version_id, actor=actor)
        return TestCaseResponse.model_validate(case)
