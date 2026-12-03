"""All job types. Importing this package registers them (see registry.get_job_type)."""

from app.jobs.types import demo, investigation, parse_log_file

__all__ = ["demo", "investigation", "parse_log_file"]
