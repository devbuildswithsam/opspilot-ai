"""Tests for knowledge base document upload and ingestion (OPS-38).

Uploaded files go to a temporary folder per test, and database changes are
rolled back. Ingestion jobs run inline (conftest), except in the worker tests.
"""

import hashlib
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.documents import get_document_service
from app.core.config import get_settings
from app.jobs import worker as worker_module
from app.models.document import Document, DocumentStatus
from app.models.knowledge import KnowledgeChunk
from app.sample_docs.simple_pdf import PdfPage, build_pdf
from app.scripts import load_documents
from app.services.audit_service import AuditService
from app.services.document_service import DocumentService, default_title

pytestmark = pytest.mark.usefixtures("require_database")

DOCUMENTS = get_settings().sample_data_dir / "documents"
SOP = DOCUMENTS / "sop-payment-gateway-db-pool.md"
GUIDE = DOCUMENTS / "guide-pos-offline-mode.txt"
RCA_PDF = DOCUMENTS / "rca-INC-10006-loyalty-consumer-oom.pdf"
MAX_BYTES = 100_000  # small limit for the tests; the samples are a few KB


@pytest.fixture
def upload_dir(tmp_path: Path) -> Path:
    return tmp_path / "uploads"


@pytest.fixture
def api(client: TestClient, db_session: Session, upload_dir: Path) -> TestClient:
    """The API client, storing documents in a temporary folder with a 100 KB limit."""
    client.app.dependency_overrides[get_document_service] = lambda: DocumentService(  # type: ignore[attr-defined]
        db_session, upload_dir, MAX_BYTES
    )
    return client


def upload(api: TestClient, name: str, content: bytes, **fields: str):
    return api.post("/api/documents", files={"file": (name, content, "x/y")}, data=fields)


def upload_sample(api: TestClient, path: Path, **fields: str):
    return upload(api, path.name, path.read_bytes(), **fields)


def stored_files(upload_dir: Path) -> list[Path]:
    return [p for p in upload_dir.rglob("*") if p.is_file()] if upload_dir.exists() else []


# --- Upload and ingestion ------------------------------------------------------------


def test_upload_markdown_sop_extracts_and_redacts(api, upload_dir):
    content = SOP.read_bytes()
    response = upload_sample(api, SOP, title="Pool exhaustion SOP", category="sop")

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Pool exhaustion SOP"
    assert body["category"] == "sop"
    assert body["file_type"] == "markdown"
    assert body["content_type"] == "text/markdown"  # decided by us, not the browser
    assert body["size_bytes"] == len(content)
    assert body["sha256"] == hashlib.sha256(content).hexdigest()
    assert body["status"] == "ready"  # ingested right away (JOB_EXECUTION=inline)
    assert body["page_count"] == 1
    assert body["redaction_counts"] == {"email": 2, "phone": 1, "token": 1}
    assert body["error"] is None and body["processed_at"] is not None
    # The ingestion job and its steps.
    job = body["job"]
    assert job["id"] == body["job_id"]
    assert job["type"] == "ingest_document" and job["status"] == "succeeded"
    assert [step["name"] for step in job["steps"]] == [
        "extract",
        "redact",
        "chunk",
        "embed",
        "finish",
    ]
    assert all(step["status"] == "succeeded" for step in job["steps"])
    assert "Redacted 4 values" in job["steps"][1]["message"]
    # The file is stored under a generated name, unchanged.
    [stored] = stored_files(upload_dir)
    assert stored.parent.name == "documents" and stored.name != SOP.name
    assert stored.read_bytes() == content

    pages = api.get(f"/api/documents/{body['id']}/pages").json()
    assert [page["page_number"] for page in pages] == [1]
    text = pages[0]["text"]
    assert text.startswith("# SOP-PAY-07")
    assert "payments-oncall@abc-tech.example" not in text
    assert "tok_fake_3Hq8Lm2Vx9Rt5Kp1" not in text
    assert "<EMAIL_1>" in text and "Bearer <TOKEN_1>" in text
    assert body["char_count"] == len(text)


def test_upload_pdf_keeps_page_numbers(api):
    response = upload_sample(api, RCA_PDF, category="rca")

    assert response.status_code == 201
    body = response.json()
    assert body["file_type"] == "pdf" and body["content_type"] == "application/pdf"
    assert body["status"] == "ready"
    assert body["page_count"] == 3
    assert body["title"] == "rca INC 10006 loyalty consumer oom"  # from the file name
    assert "3 pages" in body["job"]["steps"][0]["message"]
    assert "6 header/footer lines" in body["job"]["steps"][0]["message"]

    pages = api.get(f"/api/documents/{body['id']}/pages").json()
    assert [page["page_number"] for page in pages] == [1, 2, 3]
    assert pages[1]["text"].startswith("3. Timeline (UTC)")
    everything = "\n".join(page["text"] for page in pages)
    for planted in ("priya.menon@abc-tech.example", "+1-555-0142", "tok_fake_9Qm2Lx7Rv4Kp8Zt3"):
        assert planted not in everything
    assert "broker_password=<SECRET_1>" in everything
    # IPs are kept by default (REDACTION_REDACT_IPS=false): they're often the evidence.
    assert "10.40.2.17" in everything


def test_one_placeholder_per_value_across_pages(api):
    pages = [PdfPage(["Mail ops@abc-tech.example"]), PdfPage(["Again ops@abc-tech.example"])]
    response = upload(api, "two.pdf", build_pdf(pages))
    stored = api.get(f"/api/documents/{response.json()['id']}/pages").json()
    assert [page["text"] for page in stored] == ["Mail <EMAIL_1>", "Again <EMAIL_1>"]
    assert response.json()["redaction_counts"] == {"email": 2}


def test_upload_is_audited(api, db_session):
    document_id = upload_sample(api, GUIDE, category="guide").json()["id"]
    actions = [event.action for event in AuditService(db_session).history("document", document_id)]
    assert actions == ["document.uploaded", "document.ingested"]


def test_unreadable_pdf_marks_the_document_failed_not_the_job(api, db_session):
    response = upload(api, "scan.pdf", build_pdf([PdfPage([])]))  # a page with no text

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert "No text found" in body["error"] and "scanned" in body["error"]
    assert body["job"]["status"] == "succeeded"  # the job did its work
    assert [step["message"].split(":")[0] for step in body["job"]["steps"]] == [
        "Could not read the document",
        "Skipped",
        "Skipped",
        "Skipped",
        "Skipped",
    ]
    assert body["chunk_count"] == 0
    assert api.get(f"/api/documents/{body['id']}/pages").json() == []
    actions = [e.action for e in AuditService(db_session).history("document", body["id"])]
    assert actions == ["document.uploaded", "document.ingestion_failed"]


# --- Rejections --------------------------------------------------------------------


def test_duplicate_file_is_refused_with_the_existing_document(api, upload_dir):
    first = upload_sample(api, SOP, category="sop").json()

    again = upload(api, "renamed.md", SOP.read_bytes(), category="guide", title="Other title")

    assert again.status_code == 409
    assert f"document {first['id']}" in again.json()["detail"]
    assert len(stored_files(upload_dir)) == 1  # the duplicate wasn't kept


@pytest.mark.parametrize("name", ["notes.docx", "run.sh", "README"])
def test_wrong_extension(api, name):
    response = upload(api, name, b"hello")
    assert response.status_code == 415
    assert ".pdf, .txt, .md, .markdown" in response.json()["detail"]


def test_too_large(api, upload_dir):
    response = upload(api, "big.txt", b"a" * (MAX_BYTES + 1))
    assert response.status_code == 413
    assert stored_files(upload_dir) == []


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("empty.md", b"", "empty"),
        ("fake.pdf", b"just text, not a pdf", "doesn't look like a PDF"),
        ("latin1.txt", b"caf\xe9", "UTF-8"),
        ("nul.txt", b"a\x00b", "NUL"),
    ],
)
def test_invalid_content(api, upload_dir, name, content, message):
    response = upload(api, name, content)
    assert response.status_code == 422
    assert message in response.json()["detail"]
    assert stored_files(upload_dir) == []


def test_unknown_category_and_long_title(api):
    bad_category = upload_sample(api, SOP, category="poem")
    assert bad_category.status_code == 422
    assert "sop, rca, guide, technical, other" in bad_category.json()["detail"]

    long_title = upload_sample(api, SOP, title="x" * 201)
    assert long_title.status_code == 422


def test_missing_file_field(api):
    response = api.post("/api/documents", files={"other": ("a.md", b"# A", "text/plain")})
    assert response.status_code == 422


def test_default_category_and_title(api):
    body = upload(api, "My_runbook-v2.md", b"# Runbook\n\nRestart it.").json()
    assert body["category"] == "other"
    assert body["title"] == "My runbook v2"
    assert default_title("__.md") == "Untitled document"


# --- Reading -----------------------------------------------------------------------


def test_list_filters_and_detail(api):
    sop = upload_sample(api, SOP, category="sop").json()
    guide = upload_sample(api, GUIDE, category="guide").json()

    listed = api.get("/api/documents").json()
    assert [item["id"] for item in listed][:2] == [guide["id"], sop["id"]]  # newest first
    assert "job" not in listed[0]  # the list stays light

    only_sops = api.get("/api/documents", params={"category": "sop"}).json()
    assert sop["id"] in [item["id"] for item in only_sops]
    assert guide["id"] not in [item["id"] for item in only_sops]
    assert api.get("/api/documents", params={"status": "failed"}).json() == [
        item for item in listed if item["status"] == "failed"
    ]

    detail = api.get(f"/api/documents/{sop['id']}").json()
    assert detail["job"]["steps"][-1]["message"].startswith("Ready: 1 page")
    assert "storage_path" not in detail


def test_not_found(api):
    assert api.get("/api/documents/999999").status_code == 404
    assert api.get("/api/documents/999999/pages").status_code == 404


# --- Background worker -------------------------------------------------------------


@pytest.fixture
def worker_mode(monkeypatch):
    monkeypatch.setattr(get_settings(), "job_execution", "worker")


@pytest.mark.usefixtures("worker_mode")
def test_upload_answers_at_once_and_the_worker_ingests(api, db_session):
    body = upload_sample(api, GUIDE, category="guide").json()
    assert body["status"] == "uploaded"
    assert body["job"]["status"] == "queued"
    assert [step["status"] for step in body["job"]["steps"]] == ["pending"] * 5

    worker = worker_module.Worker(session_factory=lambda: nullcontext(db_session))
    assert worker.run_until_empty() == 1

    detail = api.get(f"/api/documents/{body['id']}").json()
    assert detail["status"] == "ready"
    assert detail["job"]["status"] == "succeeded"
    assert detail["redaction_counts"] == {"email": 2, "phone": 1, "secret": 1}


# --- Sample loader script ----------------------------------------------------------


def test_load_documents_script_is_idempotent(db_session, upload_dir, monkeypatch, capsys):
    monkeypatch.setattr(get_settings(), "upload_dir", upload_dir)
    monkeypatch.setattr(load_documents, "get_sessionmaker", lambda: lambda: nullcontext(db_session))

    assert load_documents.main([]) == 0
    assert "uploaded 4, re-ingesting 0, skipped 0" in capsys.readouterr().out
    documents = db_session.query(Document).all()
    assert {d.status for d in documents if d.title.startswith(("SOP-", "GD-", "RCA "))} == {
        DocumentStatus.READY
    }

    assert load_documents.main([]) == 0
    assert "uploaded 0, re-ingesting 0, skipped 4" in capsys.readouterr().out


def test_load_documents_reingests_documents_without_chunks(
    db_session, upload_dir, monkeypatch, capsys
):
    """Documents loaded before OPS-39 have no chunks: loading again indexes them."""
    monkeypatch.setattr(get_settings(), "upload_dir", upload_dir)
    monkeypatch.setattr(load_documents, "get_sessionmaker", lambda: lambda: nullcontext(db_session))
    assert load_documents.main([]) == 0
    sop = db_session.query(Document).filter(Document.title.startswith("SOP-PAY-07")).one()
    db_session.execute(
        delete(KnowledgeChunk).where(KnowledgeChunk.source_id == sop.id)
    )  # as if it were ingested before chunking existed
    capsys.readouterr()

    assert load_documents.main([]) == 0
    output = capsys.readouterr().out
    assert f"re-ingesting sop-payment-gateway-db-pool.md (document {sop.id})" in output
    assert "uploaded 0, re-ingesting 1, skipped 3" in output
    service = DocumentService(db_session, upload_dir, MAX_BYTES)
    chunks, embedded = service.chunk_counts(sop)
    assert chunks > 0 and embedded == chunks
