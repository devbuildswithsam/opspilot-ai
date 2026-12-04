"""All job types. Importing this package registers them (see registry.get_job_type)."""

from app.jobs.types import demo, ingest_document, investigation, parse_log_file

__all__ = ["demo", "ingest_document", "investigation", "parse_log_file"]
