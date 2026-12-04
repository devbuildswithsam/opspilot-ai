"""API shapes for knowledge base documents (OPS-38)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.document import DocumentCategory, DocumentStatus, DocumentType
from app.schemas.job import JobRead


class DocumentRead(BaseModel):
    """A knowledge base document. Where it's stored on disk is internal, so not shown."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    original_name: str
    file_type: DocumentType
    category: DocumentCategory
    content_type: str
    size_bytes: int
    sha256: str
    status: DocumentStatus
    # Filled in by ingestion. Text files count as one page.
    page_count: int | None
    char_count: int | None
    # What redaction replaced, e.g. {"email": 2, "token": 1}.
    redaction_counts: dict[str, int] | None
    error: str | None
    # The ingestion job: poll GET /api/jobs/{job_id} (or the detail below).
    job_id: int | None
    uploaded_at: datetime
    processed_at: datetime | None


class DocumentDetail(DocumentRead):
    """A document plus its ingestion job, with each step's progress."""

    job: JobRead | None


class DocumentPageRead(BaseModel):
    """One page of the document's cleaned, **redacted** text."""

    model_config = ConfigDict(from_attributes=True)

    page_number: int
    text: str
