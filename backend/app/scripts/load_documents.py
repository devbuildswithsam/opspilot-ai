"""Upload the synthetic sample documents into the knowledge base (OPS-38).

    uv run python -m app.scripts.load_documents       # sample_data/documents/manifest.json

Each file goes through the same checks as an upload in the API, and is
ingested by the background worker (start it with
`uv run python -m app.jobs.worker`, or set JOB_EXECUTION=inline). Safe to run
again: a file that is already in the knowledge base (same content) is skipped.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import RequestRejected
from app.db.session import get_sessionmaker
from app.services.document_service import DocumentService


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.scripts.load_documents",
        description="Upload the synthetic sample documents (idempotent).",
    )
    parser.add_argument("--manifest", type=Path, help="manifest.json listing the documents")
    parser.add_argument(
        "--allow-production",
        action="store_true",
        help="allow loading when APP_ENV=production (normally refused)",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.app_env == "production" and not args.allow_production:
        print("Refusing to load sample data with APP_ENV=production (use --allow-production).")
        return 1

    manifest: Path = args.manifest or settings.sample_data_dir / "documents" / "manifest.json"
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8"))["documents"]
    except FileNotFoundError:
        print(f"Manifest not found: {manifest}")
        return 1

    uploaded = skipped = 0
    with get_sessionmaker()() as session:
        service = DocumentService(session, settings.upload_dir, settings.document_upload_max_bytes)
        for entry in entries:
            path = manifest.parent / entry["file"]
            try:
                with path.open("rb") as source:
                    document = service.upload(
                        path.name, source, entry.get("title"), entry.get("category")
                    )
            except RequestRejected as error:
                if error.status_code != 409:
                    raise
                print(f"  skipped  {path.name}: {error.message}")
                skipped += 1
                continue
            print(f"  uploaded {path.name} -> document {document.id} ({document.status})")
            uploaded += 1

    print(f"Sample documents: uploaded {uploaded}, skipped {skipped} (already present).")
    if uploaded and settings.job_execution == "worker":
        print("Ingestion runs in the worker: uv run python -m app.jobs.worker")
    return 0


if __name__ == "__main__":
    sys.exit(main())
