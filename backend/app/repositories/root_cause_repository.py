"""Database queries for root causes. No commits."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.root_cause import RootCause


class RootCauseRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, root_cause_id: int) -> RootCause | None:
        return self.session.get(RootCause, root_cause_id)

    def add(self, cause: RootCause) -> RootCause:
        self.session.add(cause)
        return cause

    def list_for_incident(self, incident_id: int) -> list[RootCause]:
        """Oldest first."""
        query = select(RootCause).where(RootCause.incident_id == incident_id).order_by(RootCause.id)
        return list(self.session.scalars(query))

    def list_for_investigation(self, investigation_id: int) -> list[RootCause]:
        query = (
            select(RootCause)
            .where(RootCause.investigation_id == investigation_id)
            .order_by(RootCause.report_index, RootCause.id)
        )
        return list(self.session.scalars(query))
