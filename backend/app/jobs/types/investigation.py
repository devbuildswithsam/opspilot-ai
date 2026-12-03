"""Job type "investigation": the AI root cause analysis (OPS-28, ADR 0008).

Payload: {"investigation_id": 5}. Five steps:

    collect     the incident and what we know about it
    preprocess  the redacted evidence summary (P2), and its hash
    analyse     one LLM call with the versioned prompt
    validate    parse the answer as an RcaReport (one repair call if it's
                invalid), then check every citation against the evidence pack
    report      save the validated report and one "suspected" root cause per
                suspected cause (engineers change the status, OPS-30)

Each step keeps its output in `context.state`, so a retry after a failed
"analyse" (say, a rate limit) doesn't rebuild the evidence.
"""

import hashlib
from collections.abc import Callable

from app.ai.citations import NOT_IN_PACK, as_json, check_citations, describe
from app.ai.prompts import rca_v1
from app.ai.providers import LLMProvider, StructuredRequest, create_provider
from app.ai.rca_parsing import InvalidRcaAnswer, parse_rca_answer
from app.ai.rca_schema import RCA_SCHEMA_VERSION, RcaReport
from app.core.config import get_settings
from app.core.errors import NotFoundError, RequestRejected
from app.evidence.ids import find_evidence_ids
from app.jobs.registry import JobContext, JobStepDef, JobType, register
from app.models.investigation import Investigation, RcaReportRecord
from app.models.log_file import LogFileStatus
from app.repositories.incident_repository import IncidentRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.repositories.log_file_repository import LogFileRepository
from app.repositories.timeline_marker_repository import TimelineMarkerRepository

NAME = "investigation"
PROMPTS = {rca_v1.VERSION: rca_v1}
SCHEMA_NAME = "rca_report"


def default_provider() -> LLMProvider:
    return create_provider(get_settings())


# Which LLM provider the job uses. Tests replace it with a scripted one.
make_provider: Callable[[], LLMProvider] = default_provider


def _investigation(context: JobContext) -> Investigation:
    investigation_id = int(context.payload["investigation_id"])
    investigation = InvestigationRepository(context.session).get(investigation_id)
    if investigation is None:
        raise LookupError(f"Investigation {investigation_id} no longer exists.")
    return investigation


def _request(messages) -> StructuredRequest:
    return StructuredRequest(
        messages=messages, schema=RcaReport.model_json_schema(), schema_name=SCHEMA_NAME
    )


def collect(context: JobContext) -> str:
    investigation = _investigation(context)
    incident = IncidentRepository(context.session).get(investigation.incident_id)
    if incident is None:
        raise LookupError(f"Incident {investigation.incident_id} no longer exists.")
    files = LogFileRepository(context.session).list_for_incident(incident.id)
    parsed = sum(1 for f in files if f.status == LogFileStatus.PARSED)
    markers = TimelineMarkerRepository(context.session).list_for_incident(incident.id)
    context.state["incident_id"] = incident.id
    investigation.job_id = context.job.id  # normally linked already; makes sure
    return (
        f"{incident.title}: {parsed} parsed log file(s) of {len(files)}, "
        f"{len(markers)} timeline marker(s)."
    )


def preprocess(context: JobContext) -> str:
    # Imported here: services import the job system (circular otherwise).
    from app.services.evidence_service import EvidenceService

    investigation = _investigation(context)
    summary = EvidenceService(context.session).summary(investigation.incident_id)
    digest = hashlib.sha256(summary.text.encode("utf-8")).hexdigest()
    investigation.evidence_hash = digest
    investigation.evidence_chars = len(summary.text)
    investigation.evidence_truncated = summary.truncated
    # Redacted text only: this is what the model will see.
    context.state["evidence"] = summary.text
    context.state["evidence_hash"] = digest
    shortened = " (shortened to fit the size limit)" if summary.truncated else ""
    return (
        f"Redacted evidence summary: {len(summary.text):,} characters, "
        f"{summary.groups_included} error group(s){shortened}."
    )


def analyse(context: JobContext) -> str:
    from app.services.llm_service import CallContext, LlmService

    investigation = _investigation(context)
    prompt = PROMPTS[investigation.prompt_version]
    provider = make_provider()
    context.progress(f"Waiting for {provider.name} / {provider.model}…")
    response = LlmService(context.session, provider).generate_structured(
        _request(prompt.build_messages(context.state["evidence"])),
        CallContext(
            purpose="rca",
            prompt_version=prompt.VERSION,
            investigation_id=investigation.id,
            job_id=context.job.id,
        ),
    )
    investigation.provider = provider.name
    investigation.model = response.model
    context.state["answer"] = response.text
    context.state["provider"] = provider.name
    context.state["model"] = response.model
    tokens = f"{response.input_tokens or '?'} tokens in, {response.output_tokens or '?'} out"
    return f"{provider.name} / {response.model} answered ({tokens})."


def validate(context: JobContext) -> str:
    from app.services.llm_service import CallContext, LlmService

    answer = context.state["answer"]
    try:
        report = parse_rca_answer(answer)
        repaired = False
    except InvalidRcaAnswer as first:
        investigation = _investigation(context)
        prompt = PROMPTS[investigation.prompt_version]
        provider = make_provider()
        context.progress(f"Answer invalid ({len(first.problems)} problem(s)); asking once more…")
        messages = prompt.build_repair_messages(context.state["evidence"], answer, first.problems)
        response = LlmService(context.session, provider).generate_structured(
            _request(messages),
            CallContext(
                purpose="rca_repair",
                prompt_version=prompt.VERSION,
                investigation_id=investigation.id,
                job_id=context.job.id,
            ),
        )
        try:
            report = parse_rca_answer(response.text)
        except InvalidRcaAnswer as second:
            raise InvalidRcaAnswer(
                ["Still invalid after one repair attempt:", *second.problems]
            ) from second
        repaired = True
        context.state["model"] = response.model
    check = check_citations(
        report,
        find_evidence_ids(context.state["evidence"]),
        explain=_citation_explainer(context),
    )
    context.state["report"] = report.model_dump(mode="json")
    context.state["repaired"] = repaired
    context.state["citation_check"] = as_json(check)
    fixed = " after one repair" if repaired else ""
    return (
        f"Valid RCA report{fixed}: {len(report.findings)} finding(s), "
        f"{len(report.suspected_causes)} suspected cause(s). {describe(check)}"
    )


def _citation_explainer(context: JobContext):
    """Why an ID outside the evidence pack doesn't count, in plain words."""
    from app.services.evidence_service import EvidenceService

    evidence = EvidenceService(context.session)
    incident_id = context.state["incident_id"]

    def explain(evidence_id: str) -> str:
        try:
            resolved = evidence.resolve(evidence_id)
        except NotFoundError:
            return "doesn't exist"
        except RequestRejected:
            return "not a valid evidence ID"
        if resolved.incident_id != incident_id:
            return "belongs to another incident"
        return f"{NOT_IN_PACK} (the model wasn't shown it)"

    return explain


def save_report(context: JobContext) -> str:
    investigation = _investigation(context)
    content = context.state["report"]
    values = {
        "incident_id": investigation.incident_id,
        "schema_version": RCA_SCHEMA_VERSION,
        "prompt_version": investigation.prompt_version,
        "provider": context.state["provider"],
        "model": context.state["model"],
        "evidence_hash": context.state["evidence_hash"],
        "content": content,
        "repaired": context.state["repaired"],
        "citation_score": context.state["citation_check"]["score"],
        "citation_check": context.state["citation_check"],
    }
    if investigation.report is None:
        InvestigationRepository(context.session).add_report(
            RcaReportRecord(investigation_id=investigation.id, **values)
        )
    else:  # a retry after this step was interrupted: overwrite, don't duplicate
        for key, value in values.items():
            setattr(investigation.report, key, value)

    # One root cause per suspected cause, always with status "suspected" (OPS-30).
    from app.services.root_cause_service import RootCauseService

    unsupported = {
        item["index"]
        for item in context.state["citation_check"]["items"]
        if item["section"] == "suspected_causes" and not item["supported"]
    }
    causes = RootCauseService(context.session).create_from_report(
        investigation.incident_id, investigation.id, content["suspected_causes"], unsupported
    )
    return (
        f"Report saved with prompt {investigation.prompt_version} and model {values['model']}; "
        f"{len(causes)} suspected root cause(s) added."
    )


register(
    JobType(
        NAME,
        (
            JobStepDef("collect", collect),
            JobStepDef("preprocess", preprocess),
            JobStepDef("analyse", analyse),
            JobStepDef("validate", validate),
            JobStepDef("report", save_report),
        ),
    )
)
