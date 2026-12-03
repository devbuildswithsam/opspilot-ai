"""Database queries for audit events. Insert and read only: there is
deliberately no update or delete (the table is append-only)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent


class AuditRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, event: AuditEvent) -> AuditEvent:
        """Stage the event in the session. It's written on the caller's commit."""
        self.session.add(event)
        return event

    def list_for_entity(self, entity_type: str, entity_id: str) -> list[AuditEvent]:
        """The history of one record, oldest first."""
        statement = (
            select(AuditEvent)
            .where(AuditEvent.entity_type == entity_type, AuditEvent.entity_id == entity_id)
            # id breaks ties: events in one transaction share the same now().
            .order_by(AuditEvent.occurred_at, AuditEvent.id)
        )
        return list(self.session.scalars(statement))
