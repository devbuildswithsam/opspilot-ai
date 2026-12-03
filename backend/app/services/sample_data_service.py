"""Load the synthetic sample incidents into the database (idempotent).

- Incidents whose INC- code already exists are skipped, never overwritten.
- Each new incident gets an `incident.created` audit event (actor "seed").
- Everything is one transaction: all new incidents are saved, or none.
- Afterwards the INC- counter is moved past the highest code in the table,
  so the next incident created through the API doesn't collide.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.schemas.sample_data import SampleIncidentFile
from app.services.audit_service import AuditService, snapshot

SEED_ACTOR = "seed"
SEED_NOTE = "Synthetic sample data (sample_data/incidents)"


@dataclass
class SeedResult:
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def load_sample_file(path: Path) -> SampleIncidentFile:
    """Read and validate a sample file. Raises FileNotFoundError or ValidationError."""
    return SampleIncidentFile.model_validate_json(path.read_text(encoding="utf-8"))


class SampleDataService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.audit = AuditService(session, actor=SEED_ACTOR)

    def seed_incidents(self, data: SampleIncidentFile) -> SeedResult:
        result = SeedResult()
        codes = [item.external_ref for item in data.incidents]
        existing = set(
            self.session.scalars(
                select(Incident.external_ref).where(Incident.external_ref.in_(codes))
            )
        )

        for item in data.incidents:
            if item.external_ref in existing:
                result.skipped.append(item.external_ref)
                continue

            incident = Incident(**item.model_dump())
            # Make the list page look natural: "created" when it was detected.
            incident.created_at = incident.updated_at = (
                item.detected_at or item.started_at or datetime.now(UTC)
            )
            self.session.add(incident)
            self.session.flush()  # get the id for the audit event
            self.audit.record_created("incident", incident.id, snapshot(incident), note=SEED_NOTE)
            result.created.append(item.external_ref)

        self._move_counter_past_existing_codes()
        self.session.commit()
        return result

    def _move_counter_past_existing_codes(self) -> None:
        """Make the next generated code higher than every INC- code in the table.

        setval(seq, n) means "the next value is n + 1". GREATEST keeps the
        counter where it is if it's already further along.
        """
        self.session.execute(
            text(
                """
                SELECT setval(
                    'incident_ref_seq',
                    GREATEST(
                        (SELECT last_value FROM incident_ref_seq),
                        COALESCE(
                            (SELECT max(substring(external_ref FROM '^INC-([0-9]+)$')::bigint)
                             FROM incidents),
                            0
                        )
                    )
                )
                """
            )
        )
