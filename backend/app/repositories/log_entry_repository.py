"""Database queries for log entries. No business rules, no commits."""

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import delete, insert, or_, select
from sqlalchemy.orm import Session

from app.models.log_entry import LogEntry
from app.models.log_file import LogFile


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

    def get_many(self, entry_ids: Iterable[int]) -> dict[int, LogEntry]:
        ids = list(set(entry_ids))
        if not ids:
            return {}
        return {
            entry.id: entry
            for entry in self.session.scalars(select(LogEntry).where(LogEntry.id.in_(ids)))
        }

    def find_at_line(self, log_file_id: int, line_no: int) -> LogEntry | None:
        """The entry that covers this line (an entry can span several lines)."""
        query = select(LogEntry).where(
            LogEntry.log_file_id == log_file_id,
            LogEntry.line_no <= line_no,
            LogEntry.end_line_no >= line_no,
        )
        return self.session.scalars(query).first()

    def change_candidates(
        self, incident_id: int, keywords: Sequence[str], limit: int
    ) -> list[LogEntry]:
        """Entries whose message contains one of the keywords (any level), oldest first."""
        query = (
            select(LogEntry)
            .join(LogFile, LogFile.id == LogEntry.log_file_id)
            .where(
                LogFile.incident_id == incident_id,
                or_(*(LogEntry.message.ilike(f"%{word}%") for word in keywords)),
            )
            .order_by(LogEntry.timestamp.asc().nulls_last(), LogEntry.id)
            .limit(limit)
        )
        return list(self.session.scalars(query))
