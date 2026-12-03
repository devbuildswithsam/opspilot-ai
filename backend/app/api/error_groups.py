"""Error group routes: the incident's errors, grouped and ranked."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.incidents import IncidentId
from app.db.session import get_db
from app.schemas.error_group import ErrorGroupRead
from app.services.error_grouping_service import ErrorGroupingService

router = APIRouter(prefix="/incidents/{incident_id}/error-groups", tags=["logs"])


def get_error_grouping_service(db: Annotated[Session, Depends(get_db)]) -> ErrorGroupingService:
    return ErrorGroupingService(db)


Service = Annotated[ErrorGroupingService, Depends(get_error_grouping_service)]


@router.get("", responses={404: {"description": "Incident not found"}})
def list_error_groups(
    incident_id: IncidentId,
    service: Service,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
) -> list[ErrorGroupRead]:
    """The incident's error groups: spikes first, then the most frequent.

    Recomputed after each log upload. `sample_entry_ids` point to log entries,
    which point back to their file and line.
    """
    return [
        ErrorGroupRead.model_validate(group)
        for group in service.list_for_incident(incident_id, limit)
    ]
