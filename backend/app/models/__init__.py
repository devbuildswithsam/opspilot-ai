"""Database tables (SQLAlchemy models).

Import every model here, so `import app.models` registers all tables on
`Base.metadata` (Alembic's env.py relies on this).
"""

from app.models.incident import (
    Incident,
    IncidentCategory,
    IncidentEnvironment,
    IncidentPriority,
    IncidentStatus,
)

__all__ = [
    "Incident",
    "IncidentCategory",
    "IncidentEnvironment",
    "IncidentPriority",
    "IncidentStatus",
]
