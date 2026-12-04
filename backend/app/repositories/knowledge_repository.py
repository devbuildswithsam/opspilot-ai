"""Database queries for the knowledge index (ADR 0011). No business rules, no commits."""

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.models.knowledge import (
    EmbeddingConfig,
    EmbeddingConfigStatus,
    KnowledgeChunk,
    KnowledgeSourceType,
)

VECTOR_INDEX_PREFIX = "ix_knowledge_chunks_hnsw_cfg_"  # alembic/env.py ignores these


def vector_index_name(config: EmbeddingConfig) -> str:
    return f"{VECTOR_INDEX_PREFIX}{config.id}"


class KnowledgeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- Embedding configurations ----------------------------------------------------

    def config_by_fingerprint(self, fingerprint: str) -> EmbeddingConfig | None:
        query = select(EmbeddingConfig).where(EmbeddingConfig.fingerprint == fingerprint)
        return self.session.scalars(query).first()

    def active_config(self) -> EmbeddingConfig | None:
        query = select(EmbeddingConfig).where(
            EmbeddingConfig.status == EmbeddingConfigStatus.ACTIVE
        )
        return self.session.scalars(query).first()

    def add_config(self, config: EmbeddingConfig) -> EmbeddingConfig:
        self.session.add(config)
        self.session.flush()  # assigns the id (the index name needs it)
        return config

    def create_vector_index(self, config: EmbeddingConfig) -> str:
        """One HNSW index (cosine) for this configuration's rows only.

        The column has no fixed dimension, so the index is on the expression
        `embedding::vector(N)` and limited to this configuration's rows. A
        search must use the same expression and filter (ADR 0011, section 6).
        """
        name = vector_index_name(config)
        # Identifiers and the dimension can't be bind parameters. They're
        # integers from our own row, never user input.
        self.session.execute(
            text(
                f"CREATE INDEX IF NOT EXISTS {name} ON knowledge_chunks "
                f"USING hnsw ((embedding::vector({int(config.dimension)})) vector_cosine_ops) "
                f"WHERE embedding_config_id = {int(config.id)}"
            )
        )
        return name

    def vector_index_exists(self, config: EmbeddingConfig) -> bool:
        query = text("SELECT 1 FROM pg_indexes WHERE indexname = :name")
        return bool(self.session.execute(query, {"name": vector_index_name(config)}).scalar())

    # --- Chunks ----------------------------------------------------------------------

    def delete_chunks(
        self, config_id: int, source_type: KnowledgeSourceType, source_id: int
    ) -> None:
        self.session.execute(
            delete(KnowledgeChunk).where(
                KnowledgeChunk.embedding_config_id == config_id,
                KnowledgeChunk.source_type == source_type,
                KnowledgeChunk.source_id == source_id,
            )
        )

    def add_chunks(self, chunks: list[KnowledgeChunk]) -> None:
        self.session.add_all(chunks)

    def chunks(
        self,
        config_id: int,
        source_type: KnowledgeSourceType,
        source_id: int,
        only_unembedded: bool = False,
    ) -> list[KnowledgeChunk]:
        """One source's chunks for one configuration, in order."""
        query = (
            select(KnowledgeChunk)
            .where(
                KnowledgeChunk.embedding_config_id == config_id,
                KnowledgeChunk.source_type == source_type,
                KnowledgeChunk.source_id == source_id,
            )
            .order_by(KnowledgeChunk.chunk_index)
        )
        if only_unembedded:
            query = query.where(KnowledgeChunk.embedding.is_(None))
        return list(self.session.scalars(query))

    def chunk_counts(
        self, config_id: int, source_type: KnowledgeSourceType, source_id: int
    ) -> tuple[int, int]:
        """(chunks, chunks with an embedding) for one source and configuration."""
        query = select(func.count(), func.count(KnowledgeChunk.embedding)).where(
            KnowledgeChunk.embedding_config_id == config_id,
            KnowledgeChunk.source_type == source_type,
            KnowledgeChunk.source_id == source_id,
        )
        total, embedded = self.session.execute(query).one()
        return int(total), int(embedded)
