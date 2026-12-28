"""AuditEvent repository."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import sanitize_mapping
from app.models.audit_event import AuditEvent


class AuditRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        actor_id: str | None,
        project_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None,
        request_id: str | None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            actor_id=actor_id,
            project_id=project_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            request_id=request_id or None,
            sanitized_metadata=sanitize_mapping(metadata) if metadata else None,
        )
        self.db.add(event)
        self.db.flush()
        return event
