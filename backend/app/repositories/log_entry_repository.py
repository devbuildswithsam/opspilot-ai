"""Database queries for log entries. No business rules, no commits."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.models.log_entry import LogEntry


class LogEntryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add_many(self, rows: Sequence[dict[str, Any]]) -> None:
        """Insert many entries in one statement (much faster than one by one)."""
        if rows:
            self.session.execute(insert(LogEntry), list(rows))

    def delete_for_file(self, log_file_id: int) -> None:
        self.session.execute(delete(LogEntry).where(LogEntry.log_file_id == log_file_id))

    def list_for_file(self, log_file_id: int, limit: int = 1000, offset: int = 0) -> list[LogEntry]:
        query = (
            select(LogEntry)
            .where(LogEntry.log_file_id == log_file_id)
            .order_by(LogEntry.line_no)
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(query))
