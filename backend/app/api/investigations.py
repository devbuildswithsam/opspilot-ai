"""Investigation routes: start the AI root cause analysis, follow it, read the report."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy.orm import Session

from app.api.incidents import IncidentId
from app.db.session import get_db
from app.schemas.investigation import InvestigationRead
from app.services.investigation_service import InvestigationService

router = APIRouter(tags=["investigations"])


def get_investigation_service(db: Annotated[Session, Depends(get_db)]) -> InvestigationService:
    return InvestigationService(db)


Service = Annotated[InvestigationService, Depends(get_investigation_service)]
InvestigationId = Annotated[int, Path(ge=1, le=2_147_483_647, description="Investigation id")]
NOT_FOUND: dict[int | str, dict[str, str]] = {404: {"description": "Not found"}}


@router.post(
    "/incidents/{incident_id}/investigations",
    status_code=status.HTTP_202_ACCEPTED,
    responses={**NOT_FOUND, 409: {"description": "An investigation is already running"}},
)
def start_investigation(incident_id: IncidentId, service: Service) -> InvestigationRead:
    """Start the AI analysis of the incident's (redacted) evidence.

    It runs in the background: poll GET /api/investigations/{id} until its
    status is "succeeded" (the report is then included) or "failed".
    """
    return InvestigationRead.from_model(service.start(incident_id))


@router.get("/incidents/{incident_id}/investigations", responses=NOT_FOUND)
def list_investigations(incident_id: IncidentId, service: Service) -> list[InvestigationRead]:
    """The incident's investigations, newest first."""
    return [InvestigationRead.from_model(i) for i in service.list_for_incident(incident_id)]


@router.get("/investigations/{investigation_id}", responses=NOT_FOUND)
def get_investigation(investigation_id: InvestigationId, service: Service) -> InvestigationRead:
    """An investigation's progress and, once it has succeeded, its RCA report."""
    return InvestigationRead.from_model(service.get(investigation_id))
