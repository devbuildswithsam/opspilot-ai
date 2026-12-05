"""Job type "investigation": the AI root cause analysis (OPS-28, ADR 0008).

Payload: {"investigation_id": 5}. Eight steps:

    collect            the incident and what we know about it
    check_evidence     what there is to work with, and the gaps (OPS-62)
    search_knowledge   knowledge base passages for the incident (OPS-42)
    similar_incidents  similar past incidents and their resolutions (OPS-42)
    preprocess  the evidence pack: the redacted log evidence summary (P2) plus
                the retrieved passages and incidents (within their share of
                the size limit), and its hash
    analyse     one LLM call with the versioned prompt
    validate    parse the answer as an RcaReport (one repair call if it's
                invalid), then check every citation against the evidence pack
    report      save the validated report and one "suspected" root cause per
                suspected cause (engineers change the status, OPS-30)

Each step keeps its output in `context.state`, so a retry after a failed
"analyse" (say, a rate limit) doesn't rebuild the evidence.

**The investigation adapts to its evidence (OPS-62, ADR 0014).** Steps with
a `should_run` check are skipped, with the reason shown in "How it ran":

- nothing to analyse (no parsed logs, no timeline markers): retrieval,
  preprocess, analyse and validate are skipped. No model is called; the
  report says so and the evidence check lists what to upload.
- the two retrieval steps: skipped for prompts that don't use knowledge
  (rca_v1, ADR 0013), when INVESTIGATION_RETRIEVAL_SHARE is 0, and (the
  knowledge search) when the knowledge base has no ready documents.

The retrieval steps never fail the job: the embedder down or a rebuild in
progress means "skipped" (decided while running) and the report is written
from the log evidence.
"""

import hashlib
from collections.abc import Callable

from app.ai.citations import NOT_IN_PACK, as_json, check_citations, describe
from app.ai.prompts import RCA_PROMPTS
from app.ai.providers import LLMProvider, StructuredRequest, create_provider
from app.ai.rca_parsing import InvalidRcaAnswer, parse_rca_answer
from app.ai.rca_schema import RCA_SCHEMA_VERSION, RcaReport
from app.core.config import get_settings
from app.core.errors import NotFoundError, RequestRejected
from app.evidence.ids import (
    DocumentChunkEvidence,
    IncidentEvidence,
    InvalidEvidenceId,
    find_evidence_ids,
    parse_evidence_id,
)
from app.evidence.knowledge_context import RetrievedItem, build_knowledge_block
from app.jobs.registry import JobContext, JobStepDef, JobType, register
from app.models.investigation import (
    NO_ANALYSIS_MODEL,
    NO_ANALYSIS_PROVIDER,
    Investigation,
    RcaReportRecord,
)
from app.models.log_file import LogFileStatus
from app.preprocessing.evidence_check import (
    NONE,
    EvidenceCheck,
    LogFileFact,
    check_evidence,
)
from app.repositories.document_repository import DocumentRepository
from app.repositories.error_group_repository import ErrorGroupRepository
from app.repositories.incident_repository import IncidentRepository
from app.repositories.investigation_repository import InvestigationRepository
from app.repositories.log_entry_repository import LogEntryRepository
from app.repositories.log_file_repository import LogFileRepository
from app.repositories.timeline_marker_repository import TimelineMarkerRepository

NAME = "investigation"
PROMPTS = RCA_PROMPTS
SCHEMA_NAME = "rca_report"
NOT_SHOWN_KNOWLEDGE = "not one of the passages or incidents the model was shown"
NOTHING_TO_ANALYSE = (
    "Skipped: there are no parsed logs or timeline markers to analyse (see the evidence check)."
)
NO_DOCUMENTS = "Skipped: the knowledge base has no ready documents."
NO_ANALYSIS_SUMMARY = (
    "Not enough evidence to analyse yet: this incident has no parsed log files and no "
    "timeline markers, so no AI analysis was run (nothing was sent to a model). "
    "Upload the logs listed under the evidence check, then investigate again."
)
ERROR_LEVELS = {"WARN", "ERROR", "FATAL"}
MAX_SERVICES = 500


def default_provider() -> LLMProvider:
    return create_provider(get_settings())


# Which LLM provider the job uses. Tests replace it with a scripted one.
make_provider: Callable[[], LLMProvider] = default_provider

# Leaves retrieved items out of the evidence (returns the reason, or None to
# keep one). Only the evaluation runner sets it, so that a scenario's own
# answer can't reach its evidence through a past incident or document.
retrieval_guard: Callable[[RetrievedItem], str | None] | None = None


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


def check_evidence_step(context: JobContext) -> str:
    """What there is to work with and what's missing (OPS-62). No LLM."""
    investigation = _investigation(context)
    incident_id = context.state["incident_id"]
    session = context.session
    incident = IncidentRepository(session).get(incident_id)
    files = [
        LogFileFact(f.original_name, f.status.value)
        for f in LogFileRepository(session).list_for_incident(incident_id)
    ]
    groups = ErrorGroupRepository(session)
    messages = (
        entry.message
        for entry in groups.error_candidates(incident_id)
        if entry.level in ERROR_LEVELS
    )
    check = check_evidence(
        files=files,
        error_messages=messages,
        services_with_logs=LogEntryRepository(session).distinct_values(
            incident_id, "service", MAX_SERVICES
        ),
        error_groups=len(groups.list_for_incident(incident_id, limit=10_000)),
        markers=len(TimelineMarkerRepository(session).list_for_incident(incident_id)),
        knowledge_documents=len(DocumentRepository(session).ready_ids()),
        affected_system=incident.affected_system if incident else None,
    )
    context.state["evidence_check"] = check.to_json()
    investigation.evidence_check = check.to_json()
    return check.summary()


def _evidence(context: JobContext) -> EvidenceCheck | None:
    data = context.state.get("evidence_check")
    return EvidenceCheck.from_json(data) if data else None


def _nothing_to_analyse(context: JobContext) -> bool:
    check = _evidence(context)
    return check is not None and check.level == NONE


def skip_without_evidence(context: JobContext) -> str | None:
    """should_run for the steps that need something to analyse."""
    return NOTHING_TO_ANALYSE if _nothing_to_analyse(context) else None


def _uses_knowledge(context: JobContext) -> bool:
    prompt = PROMPTS[_investigation(context).prompt_version]
    return getattr(prompt, "USES_KNOWLEDGE", False)


def _retrieval_off(context: JobContext) -> str | None:
    """Why this investigation doesn't retrieve anything, or None if it does."""
    if _nothing_to_analyse(context):
        return NOTHING_TO_ANALYSE
    if not _uses_knowledge(context):
        version = _investigation(context).prompt_version
        return f"Skipped: prompt {version} uses the log evidence only."
    if get_settings().investigation_retrieval_share <= 0:
        return "Skipped: INVESTIGATION_RETRIEVAL_SHARE is 0 (retrieval is off)."
    return None


def _record_skip(context: JobContext, key: str, reason: str | None) -> str | None:
    """Keep a "skipped" result for the investigation's retrieval snapshot."""
    from app.services.investigation_knowledge_service import SKIPPED, RetrievalResult

    if reason is not None:
        context.state[key] = RetrievalResult(status=SKIPPED, message=reason).to_json()
    return reason


def skip_knowledge_search(context: JobContext) -> str | None:
    reason = _retrieval_off(context)
    if reason is None:
        check = _evidence(context)
        if check is not None and check.knowledge_documents == 0:
            reason = NO_DOCUMENTS
    return _record_skip(context, "knowledge_search", reason)


def skip_similar_incidents(context: JobContext) -> str | None:
    return _record_skip(context, "similar_incidents", _retrieval_off(context))


def search_knowledge(context: JobContext) -> str:
    from app.services.investigation_knowledge_service import InvestigationKnowledgeService

    result = InvestigationKnowledgeService(context.session).search_knowledge(
        context.state["incident_id"], retrieval_guard
    )
    context.state["knowledge_search"] = result.to_json()
    return result.message


def similar_incidents(context: JobContext) -> str:
    from app.services.investigation_knowledge_service import InvestigationKnowledgeService

    result = InvestigationKnowledgeService(context.session).similar_incidents(
        context.state["incident_id"], retrieval_guard
    )
    context.state["similar_incidents"] = result.to_json()
    return result.message


def preprocess(context: JobContext) -> str:
    # Imported here: services import the job system (circular otherwise).
    from app.services.evidence_service import EvidenceService
    from app.services.investigation_knowledge_service import RetrievalResult

    investigation = _investigation(context)
    settings = get_settings()
    total = settings.evidence_summary_max_chars

    # Retrieved items first take at most their share of the budget; the log
    # evidence gets everything else (so always at least 1 - share of it).
    searches = {
        key: RetrievalResult.from_json(context.state[key])
        for key in ("knowledge_search", "similar_incidents")
        if key in context.state and _uses_knowledge(context)
    }
    items = [item for result in searches.values() for item in result.items]
    block = build_knowledge_block(items, int(total * settings.investigation_retrieval_share))
    summary = EvidenceService(context.session, total - len(block.text)).summary(
        investigation.incident_id
    )

    pack = summary.text + ("\n\n" + block.text if block.text else "")
    digest = hashlib.sha256(pack.encode("utf-8")).hexdigest()
    investigation.evidence_hash = digest
    investigation.evidence_chars = len(summary.text) + len(block.text)
    investigation.evidence_truncated = summary.truncated or bool(block.left_out)
    if searches:
        investigation.retrieval = {
            **{key: result.to_json() for key, result in searches.items()},
            "budget_chars": int(total * settings.investigation_retrieval_share),
            "used_chars": len(block.text),
            "in_pack": [item.evidence_id for item in block.included],
            "left_out": [item.evidence_id for item in block.left_out],
        }
    # Redacted text only: this is what the model will see. The pack's IDs are
    # the log evidence's IDs plus the retrieved items' own IDs (not IDs that
    # happen to be written inside a retrieved document).
    context.state["evidence"] = summary.text
    context.state["knowledge"] = block.text
    context.state["pack_ids"] = find_evidence_ids(summary.text) + [
        item.evidence_id for item in block.included
    ]
    context.state["evidence_hash"] = digest
    shortened = " (shortened to fit the size limit)" if summary.truncated else ""
    knowledge = ""
    if searches:
        knowledge = (
            f" Reference material: {len(block.included)} item(s), {len(block.text):,} characters"
        )
        knowledge += f" ({len(block.left_out)} didn't fit)." if block.left_out else "."
    return (
        f"Redacted evidence summary: {len(summary.text):,} characters, "
        f"{summary.groups_included} error group(s){shortened}.{knowledge}"
    )


def _messages(context: JobContext, prompt):
    if getattr(prompt, "USES_KNOWLEDGE", False):
        return prompt.build_messages(context.state["evidence"], context.state.get("knowledge", ""))
    return prompt.build_messages(context.state["evidence"])


def _repair_messages(context: JobContext, prompt, answer: str, problems: list[str]):
    if getattr(prompt, "USES_KNOWLEDGE", False):
        return prompt.build_repair_messages(
            context.state["evidence"], answer, problems, context.state.get("knowledge", "")
        )
    return prompt.build_repair_messages(context.state["evidence"], answer, problems)


def analyse(context: JobContext) -> str:
    from app.services.llm_service import CallContext, LlmService

    investigation = _investigation(context)
    prompt = PROMPTS[investigation.prompt_version]
    provider = make_provider()
    context.progress(f"Waiting for {provider.name} / {provider.model}…")
    response = LlmService(context.session, provider).generate_structured(
        _request(_messages(context, prompt)),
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
        messages = _repair_messages(context, prompt, answer, first.problems)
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
    pack_ids = context.state.get("pack_ids") or find_evidence_ids(context.state["evidence"])
    check = check_citations(report, pack_ids, explain=_citation_explainer(context))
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
            if isinstance(parse_evidence_id(evidence_id), DocumentChunkEvidence | IncidentEvidence):
                return NOT_SHOWN_KNOWLEDGE
        except InvalidEvidenceId:
            return "not a valid evidence ID"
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


def _no_analysis_report(context: JobContext, investigation: Investigation) -> str:
    """Nothing to analyse: a short report written without a model, no root causes."""
    content = RcaReport(summary=NO_ANALYSIS_SUMMARY).model_dump(mode="json")
    values = {
        "incident_id": investigation.incident_id,
        "schema_version": RCA_SCHEMA_VERSION,
        "prompt_version": investigation.prompt_version,
        "provider": NO_ANALYSIS_PROVIDER,
        "model": NO_ANALYSIS_MODEL,
        "evidence_hash": hashlib.sha256(b"").hexdigest(),
        "content": content,
        "repaired": False,
        "citation_score": None,
        "citation_check": None,
    }
    if investigation.report is None:
        InvestigationRepository(context.session).add_report(
            RcaReportRecord(investigation_id=investigation.id, **values)
        )
    else:
        for key, value in values.items():
            setattr(investigation.report, key, value)
    return "No AI analysis: there was nothing to analyse. The report lists what to upload."


def save_report(context: JobContext) -> str:
    investigation = _investigation(context)
    if _nothing_to_analyse(context):
        return _no_analysis_report(context, investigation)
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
            JobStepDef("check_evidence", check_evidence_step),
            JobStepDef("search_knowledge", search_knowledge, skip_knowledge_search),
            JobStepDef("similar_incidents", similar_incidents, skip_similar_incidents),
            JobStepDef("preprocess", preprocess, skip_without_evidence),
            JobStepDef("analyse", analyse, skip_without_evidence),
            JobStepDef("validate", validate, skip_without_evidence),
            JobStepDef("report", save_report),
        ),
    )
)
