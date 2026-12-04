"""Creating, reading and retrying background jobs (ADR 0009).

`enqueue` stores a job with one "pending" row per step and returns at once.
The worker process runs it later. With JOB_EXECUTION=inline (tests, quick
experiments) it runs straight away instead, inside the caller's request.
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import NotFoundError, RequestRejected
from app.jobs.registry import get_job_type
from app.jobs.runner import run_job
from app.models.job import Job, JobStatus, JobStep, StepStatus
from app.repositories.job_repository import JobRepository
from app.services.audit_service import AuditService

ENTITY = "job"


class JobService:
    def __init__(self, session: Session, audit: AuditService | None = None) -> None:
        self.session = session
        self.jobs = JobRepository(session)
        self.audit = audit or AuditService(session)

    def enqueue(
        self,
        job_type: str,
        payload: dict[str, Any],
        incident_id: int | None = None,
        *,
        claim: bool = False,
    ) -> Job:
        """Store a new queued job (commits). Unknown job types raise UnknownJobType.

        `claim=True` stores it as already "running" instead, so no worker takes
        it: the caller runs it itself with `run_job` (a CLI that shows progress).
        """
        definition = get_job_type(job_type)
        job = self.jobs.add(
            Job(
                type=job_type,
                status=JobStatus.QUEUED,
                incident_id=incident_id,
                payload=payload,
                attempts=0,
                steps=[
                    JobStep(position=index, name=step.name, status=StepStatus.PENDING)
                    for index, step in enumerate(definition.steps, start=1)
                ],
            )
        )
        if claim:
            job.status = JobStatus.RUNNING
            job.attempts = 1
            job.started_at = job.heartbeat_at = datetime.now(UTC)
        self.session.commit()
        if claim:
            return job
        return self._run_inline_if_configured(job)

    def get(self, job_id: int) -> Job:
        job = self.jobs.get(job_id)
        if job is None:
            raise NotFoundError("Job", job_id)
        return job

    def list_recent(self, incident_id: int | None = None, limit: int = 20) -> list[Job]:
        return self.jobs.list_recent(incident_id, limit)

    def retry(self, job_id: int) -> Job:
        """Queue a failed job again. It continues at its failed step."""
        job = self.get(job_id)
        if job.status != JobStatus.FAILED:
            raise RequestRejected(
                409, f"Only failed jobs can be retried (this one is {job.status})."
            )
        for step in job.steps:
            if step.status in (StepStatus.FAILED, StepStatus.RUNNING):
                step.status = StepStatus.PENDING
                step.started_at = step.finished_at = None
                step.message = None
        previous_error = job.error
        job.status = JobStatus.QUEUED
        job.error = None
        job.finished_at = None
        self.audit.record(
            action="job.retried",
            entity_type=ENTITY,
            entity_id=job.id,
            before={"status": JobStatus.FAILED.value, "error": previous_error},
            after={"status": JobStatus.QUEUED.value},
        )
        self.session.commit()
        return self._run_inline_if_configured(job)

    def _run_inline_if_configured(self, job: Job) -> Job:
        if get_settings().job_execution == "inline":
            return run_job(self.session, job)
        return job
