"""The knowledge index: embedding configurations, chunking and embedding (ADR 0011, OPS-39).

Three jobs:

1. **The current configuration.** `current_config()` finds (or registers)
   the `embedding_configs` row for the settings' fingerprint: provider,
   model, model version, dimension and chunking version. A new row gets its
   own HNSW index. The very first configuration becomes "active" at once;
   a later one (the settings changed) stays "building" until the re-embedding
   job (OPS-43) has rebuilt the index with it and switches it on.
2. **Chunking** a document's redacted pages into `knowledge_chunks` rows
   (without vectors yet), for the current configuration.
3. **Embedding** those rows in batches. Only rows without a vector are sent,
   so a retried job continues where it stopped.

Only redacted text exists in `document_pages`, so only redacted text is
ever chunked and sent to the embedding provider.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.embeddings import EmbeddingProvider, embedding_provider_for
from app.ai.providers import LLMError
from app.core.config import Settings, get_settings
from app.core.errors import RequestRejected
from app.models.document import Document, DocumentPage
from app.models.knowledge import (
    EmbeddingConfig,
    EmbeddingConfigStatus,
    KnowledgeChunk,
    KnowledgeSourceType,
)
from app.preprocessing.chunking import Chunk, chunk_document
from app.repositories.knowledge_repository import KnowledgeRepository
from app.services.audit_service import AuditService
from app.services.embedding_service import EMBEDDING_PURPOSE, EmbeddingService
from app.services.llm_service import CallContext

CONFIG_ENTITY = "embedding_config"
DOCUMENT = KnowledgeSourceType.DOCUMENT


class IndexUnavailable(Exception):
    """The active configuration's embedder can't be used, and the settings point to
    a new configuration (a rebuild is pending): the caller answers "re-indexing"."""


@dataclass(frozen=True)
class EmbedOutcome:
    embedded: int  # chunks embedded now
    calls: int  # API calls (batches) made
    provider: str
    model: str


class KnowledgeIndexService:
    def __init__(
        self,
        session: Session,
        settings: Settings | None = None,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.repository = KnowledgeRepository(session)
        self.audit = audit or AuditService(session)

    # --- Configurations --------------------------------------------------------------

    def find_current_config(self) -> EmbeddingConfig | None:
        """The row for the settings' fingerprint, if it was registered already."""
        return self.repository.config_by_fingerprint(self.settings.embedding_fingerprint)

    def current_config(self) -> EmbeddingConfig:
        """The row for the settings' fingerprint, registering it (and its index) if new."""
        existing = self.find_current_config()
        if existing is not None:
            return existing
        identity = self.settings.embedding_identity
        config = EmbeddingConfig(
            fingerprint=self.settings.embedding_fingerprint,
            provider=str(identity["provider"]),
            base_url=(
                self.settings.embedding_base_url
                if self.settings.embedding_provider == "openai_compatible"
                else None
            ),
            model=str(identity["model"]),
            model_version=str(identity["model_version"]),
            dimension=int(identity["dimension"]),
            chunking_version=str(identity["chunking_version"]),
            status=EmbeddingConfigStatus.BUILDING,
        )
        try:
            with self.session.begin_nested():  # a savepoint: another process may win the race
                self.repository.add_config(config)
                self.repository.create_vector_index(config)
                first = self.repository.active_config() is None
                if first:
                    config.status = EmbeddingConfigStatus.ACTIVE
                    config.activated_at = datetime.now(UTC)
                self.audit.record(
                    action="embedding_config.registered",
                    entity_type=CONFIG_ENTITY,
                    entity_id=config.id,
                    after={"fingerprint": config.fingerprint, **identity, "status": config.status},
                    note=(
                        "First embedding configuration: active at once."
                        if first
                        else "Settings changed: re-embedding (OPS-43) must build this index."
                    ),
                )
        except IntegrityError:
            found = self.find_current_config()
            if found is None:
                raise
            return found
        return config

    def provider_for(self, config: EmbeddingConfig) -> EmbeddingProvider:
        """Rebuild the embedder that made (or makes) this configuration's vectors."""
        return embedding_provider_for(
            self.settings,
            provider=config.provider,
            base_url=config.base_url,
            model=config.model,
            dimension=config.dimension,
        )

    def embed_for_search(
        self,
        config: EmbeddingConfig,
        text: str,
        context: CallContext,
        *,
        embedder_for: Callable[[EmbeddingConfig], EmbeddingProvider] | None = None,
        as_query: bool = True,
        what: str = "the question",
    ) -> list[float]:
        """Embed a (redacted) search text with `config`'s own embedder, so it can be
        compared with that configuration's vectors (OPS-40, used by OPS-41 too).

        A question is embedded as a query (`embed_query`); a whole text that is
        compared with texts of the same kind (an incident profile) as a document.
        If the embedder fails: IndexUnavailable during a rebuild (the old embedder
        may be gone; never mix configurations), otherwise a 503.
        """
        rebuilding = config.fingerprint != self.settings.embedding_fingerprint
        try:
            service = EmbeddingService(self.session, (embedder_for or self.provider_for)(config))
            if as_query:
                return service.embed_query(text, context)
            return service.embed([text], context)[0]
        except (LLMError, ValueError) as error:
            if rebuilding:
                raise IndexUnavailable(str(error)) from error
            raise RequestRejected(
                503, f"The embedding provider could not embed {what}: {error}"
            ) from error

    # --- Documents -------------------------------------------------------------------

    def chunk_document(
        self, document: Document, pages: list[DocumentPage]
    ) -> tuple[EmbeddingConfig, list[KnowledgeChunk]]:
        """Replace the document's chunks (current configuration) with fresh ones, unembedded."""
        config = self.current_config()
        chunks: list[Chunk] = chunk_document(
            [(page.page_number, page.text) for page in pages],
            document.file_type.value,
            size=self.settings.chunk_size_chars,
            overlap=self.settings.chunk_overlap_chars,
        )
        self.repository.delete_chunks(config.id, DOCUMENT, document.id)
        rows = [
            KnowledgeChunk(
                embedding_config_id=config.id,
                source_type=DOCUMENT,
                source_id=document.id,
                chunk_index=chunk.index,
                section=chunk.section,
                page=chunk.page,
                char_start=chunk.char_start,
                char_end=chunk.char_end,
                text=chunk.text,
            )
            for chunk in chunks
        ]
        self.repository.add_chunks(rows)
        self.session.flush()
        return config, rows

    def embed_document(
        self,
        document: Document,
        config: EmbeddingConfig,
        *,
        job_id: int | None = None,
        provider: EmbeddingProvider | None = None,
        on_batch: Callable[[int, int], None] | None = None,
    ) -> EmbedOutcome:
        """Embed the document's chunks that have no vector yet (all of them, normally)."""
        rows = self.repository.chunks(config.id, DOCUMENT, document.id, only_unembedded=True)
        embedder = provider or self.provider_for(config)
        service = EmbeddingService(self.session, embedder)
        # The heading path is embedded with the text: it often says what the
        # paragraph is about. The stored, cited text is the chunk alone.
        context = CallContext(EMBEDDING_PURPOSE, job_id=job_id)
        # One batch at a time, saving each batch's vectors as they arrive: a
        # retried job then only sends what is still missing.
        for start in range(0, len(rows), service.batch_size):
            batch = rows[start : start + service.batch_size]
            vectors = service.embed([_embedding_text(row) for row in batch], context)
            now = datetime.now(UTC)
            for row, vector in zip(batch, vectors, strict=True):
                row.embedding = vector
                row.embedded_at = now
            self.session.flush()
            if on_batch is not None:
                on_batch(start + len(batch), len(rows))
        return EmbedOutcome(
            embedded=len(rows),
            calls=service.batches,
            provider=embedder.name,
            model=embedder.model,
        )

    def document_counts(self, document_id: int) -> tuple[int, int]:
        """(chunks, embedded chunks) of a document in the current configuration."""
        config = self.find_current_config()
        if config is None:
            return 0, 0
        return self.repository.chunk_counts(config.id, DOCUMENT, document_id)

    def document_chunks(
        self, document_id: int
    ) -> tuple[EmbeddingConfig | None, list[KnowledgeChunk]]:
        """The document's chunks in the current configuration, in order."""
        config = self.find_current_config()
        if config is None:
            return None, []
        return config, self.repository.chunks(config.id, DOCUMENT, document_id)


def _embedding_text(row: KnowledgeChunk) -> str:
    return f"{row.section}\n\n{row.text}" if row.section else row.text
