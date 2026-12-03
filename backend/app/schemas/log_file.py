"""API shapes for uploaded log files."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.log_file import LogFileStatus


class LogFileRead(BaseModel):
    """An uploaded log file. Where it's stored on disk is internal, so not shown."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    incident_id: int
    original_name: str
    size_bytes: int
    sha256: str
    content_type: str
    status: LogFileStatus
    uploaded_at: datetime
