"""The evaluation's own knowledge index (OPS-42).

rca_v2 investigations search the knowledge base and similar past incidents.
For the evaluation to mean the same thing on every machine, the runner
doesn't use whatever happens to be indexed in the database: inside its
rolled-back transaction it builds a fresh index of the **synthetic sample
data only** and makes it the active one:

1. Register an embedding configuration that uses the offline **mock
   embedder** (model version "evaluation-corpus-v1", so it never collides
   with the configuration your own settings use) and make it the active one.
   Every other configuration is retired, inside the transaction only.
2. Seed the sample incidents (sample_data/incidents, idempotent: existing
   ones are reused) with their confirmed root causes and validated
   resolutions, and embed their profiles into this configuration.
3. Load the sample documents (sample_data/documents; a document already in
   the database is reused), and chunk and embed their redacted pages into
   this configuration.

Nothing else is indexed in it, so the incidents the runner creates for the
scenarios (and any incident or document of your own) can never be found.
(The runner turns the automatic embedding of changed incidents off for the
run, or each scenario incident would be added to this index: see
`NO_AUTO_EMBED` in run.py.)
The transaction is rolled back at the end, so all of this disappears again.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import RequestRejected
from app.jobs.runner import run_job
from app.models.document import Document, DocumentCategory
from app.models.job import JobStatus
from app.models.knowledge import EmbeddingConfig, EmbeddingConfigStatus
from app.repositories.document_repository import DocumentRepository
from app.repositories.incident_repository import IncidentRepository
from app.repositories.job_repository import JobRepository
from app.services.document_service import DocumentService
from app.services.incident_index_service import IncidentIndexService
from app.services.knowledge_index_service import KnowledgeIndexService
from app.services.sample_data_service import SampleDataService, load_sample_file

CORPUS_VERSION = "evaluation-corpus-v1"


@dataclass
class Corpus:
    config: EmbeddingConfig
    # incident id -> (INC- code, the redacted profile text that was indexed)
    incidents: dict[int, tuple[str, str]] = field(default_factory=dict)
    # document id -> (title, category)
    documents: dict[int, tuple[str, DocumentCategory]] = field(default_factory=dict)
    # document id -> its file name in the sample manifest (the ground truth's name for it)
    files: dict[int, str] = field(default_factory=dict)
    chunks: int = 0


def corpus_settings(settings: Settings, configured_embedder: bool = False) -> Settings:
    """The settings the corpus is built with: the mock embedder, own version.

    With `configured_embedder` (OPS-45: `--configured-embedder`) the embedder
    from your settings is used instead (e.g. a real model through
    EMBEDDING_PROVIDER=openai_compatible), still under its own model version
    so it never collides with your own index."""
    if configured_embedder:
        version = f"{CORPUS_VERSION}+{settings.embedding_model_version or 'default'}"
        return settings.model_copy(update={"embedding_model_version": version})
    return settings.model_copy(
        update={
            "embedding_provider": "mock",
            "embedding_base_url": None,
            "embedding_model": None,
            "embedding_model_version": CORPUS_VERSION,
        }
    )


def build_corpus(
    session: Session,
    settings: Settings,
    upload_dir: Path,
    log: Callable[[str], None] = print,
    configured_embedder: bool = False,
) -> Corpus:
    """Build and activate the evaluation index in `session` (see the module docstring)."""
    own = corpus_settings(settings, configured_embedder)
    index = KnowledgeIndexService(session, own)
    config = index.current_config()
    for other in session.scalars(
        select(EmbeddingConfig).where(
            EmbeddingConfig.status == EmbeddingConfigStatus.ACTIVE, EmbeddingConfig.id != config.id
        )
    ):
        other.status = EmbeddingConfigStatus.RETIRED
    session.flush()
    config.status = EmbeddingConfigStatus.ACTIVE
    session.flush()
    corpus = Corpus(config)

    _incidents(session, settings, own, corpus)
    _documents(session, settings, index, upload_dir, corpus, log)
    session.commit()  # releases the savepoint; the outer transaction is still rolled back
    log(
        f"Evaluation corpus: {len(corpus.incidents)} sample incidents, "
        f"{len(corpus.documents)} sample documents ({corpus.chunks} chunks), "
        f"{config.provider} embedder ({config.model})."
    )
    return corpus


def _incidents(session: Session, settings: Settings, own: Settings, corpus: Corpus) -> None:
    data = load_sample_file(settings.sample_data_dir / "incidents" / "incidents.json")
    SampleDataService(session).seed_incidents(data)
    incidents = IncidentRepository(session)
    profiles = IncidentIndexService(session, own)
    for item in data.incidents:
        incident = incidents.get_by_ref(item.external_ref)
        if incident is None:
            continue
        outcome = profiles.embed_incident(incident.id)
        stored = profiles.stored_chunk(outcome.config, incident.id)
        corpus.incidents[incident.id] = (incident.external_ref, stored.text if stored else "")


def _documents(
    session: Session,
    settings: Settings,
    index: KnowledgeIndexService,
    upload_dir: Path,
    corpus: Corpus,
    log: Callable[[str], None],
) -> None:
    manifest = settings.sample_data_dir / "documents" / "manifest.json"
    entries = json.loads(manifest.read_text(encoding="utf-8"))["documents"]
    service = DocumentService(session, upload_dir, settings.document_upload_max_bytes)
    documents = DocumentRepository(session)
    for entry in entries:
        path = manifest.parent / entry["file"]
        document = documents.find_by_hash(hashlib.sha256(path.read_bytes()).hexdigest())
        if document is None:
            try:
                with path.open("rb") as source:
                    document = service.upload(
                        path.name, source, entry.get("title"), entry.get("category")
                    )
            except RequestRejected as error:
                log(f"  sample document {path.name} skipped: {error.message}")
                continue
            _run_ingestion(session, document)
        pages = documents.pages(document.id)
        if not pages:
            log(f"  sample document {path.name} skipped: its text could not be read")
            continue
        config, rows = index.chunk_document(document, pages)
        index.embed_document(document, config)
        corpus.documents[document.id] = (document.title, document.category)
        corpus.files[document.id] = entry["file"]
        corpus.chunks += len(rows)


def _run_ingestion(session: Session, document: Document) -> None:
    """Extract and redact the new document's text now (with a worker it's only queued)."""
    if document.job_id is None:
        return
    job = JobRepository(session).get(document.job_id)
    if job is not None and job.status == JobStatus.QUEUED:
        run_job(session, job)
    session.refresh(document)
