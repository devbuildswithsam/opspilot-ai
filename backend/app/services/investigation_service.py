"""Starting and reading AI investigations (OPS-28, ADR 0008).

`start` saves an Investigation, records it in the audit log and queues the
"investigation" background job. The job (app/jobs/types/investigation.py)
does the work and saves the validated RCA report.

Only one investigation per incident may be queued or running at a time:
starting a second one meanwhile is answered with 409.
"""

from sqlalchemy.orm import Session

from app.ai.prompts import CURRENT_RCA_PROMPT
from app.core.errors import NotFoundError, RequestRejected
from app.jobs.types import investigation as investigation_job
from app.models.investigation import Investigation
from app.repositories.incident_repository import IncidentRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.services.audit_service import AuditService
from app.services.job_service import JobService

ENTITY = "investigation"


class InvestigationService:
    def __init__(self, session: Session, audit: AuditService | None = None) -> None:
        self.session = session
        self.incidents = IncidentRepository(session)
        self.investigations = InvestigationRepository(session)
        self.audit = audit or AuditService(session)

    def start(self, incident_id: int, prompt_version: str | None = None) -> Investigation:
        """Queue an investigation. `prompt_version` (default: the current prompt) is
        only chosen by the evaluation runner; the API always uses the current one."""
        version = prompt_version or CURRENT_RCA_PROMPT.VERSION
        if version not in investigation_job.PROMPTS:
            raise RequestRejected(422, f"Unknown prompt version {version!r}.")
        self._require_incident(incident_id)
        running = self.investigations.active_for_incident(incident_id)
        if running is not None:
            raise RequestRejected(
                409,
                f"Investigation {running.id} of this incident is still running. "
                "Wait for it to finish.",
            )
        investigation = self.investigations.add(
            Investigation(
                incident_id=incident_id,
                # Until users log in, the configured default actor started it.
                created_by=self.audit.actor,
                prompt_version=version,
            )
        )
        self.session.flush()
        self.audit.record(
            action="investigation.started",
            entity_type=ENTITY,
            entity_id=investigation.id,
            after={"incident_id": incident_id, "prompt_version": investigation.prompt_version},
        )
        self.session.commit()

        # Queue the job (with JOB_EXECUTION=inline it runs right here).
        job = JobService(self.session, self.audit).enqueue(
            investigation_job.NAME, {"investigation_id": investigation.id}, incident_id
        )
        investigation = self.get(investigation.id)
        investigation.job_id = job.id
        self.session.commit()
        return investigation

    def list_for_incident(self, incident_id: int) -> list[Investigation]:
        self._require_incident(incident_id)
        return self.investigations.list_for_incident(incident_id)

    def get(self, investigation_id: int) -> Investigation:
        investigation = self.investigations.get(investigation_id)
        if investigation is None:
            raise NotFoundError("Investigation", investigation_id)
        return investigation

    def _require_incident(self, incident_id: int) -> None:
        if self.incidents.get(incident_id) is None:
            raise NotFoundError("Incident", incident_id)
