"""Integrations (P7, ADR 0016): Jira, Grafana and the CRM.

Only reads here. Writes (a Jira defect) run only for an approved pending
action.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.mcp_tool_call import McpCallStatus
from app.schemas.mcp import IntegrationCallCreate, IntegrationStatus, McpToolCallRead
from app.services.integration_service import IntegrationService

router = APIRouter(tags=["integrations"])


def get_integration_service(db: Annotated[Session, Depends(get_db)]) -> IntegrationService:
    return IntegrationService(db)


Service = Annotated[IntegrationService, Depends(get_integration_service)]


@router.get("/integrations")
def list_integrations(service: Service) -> list[IntegrationStatus]:
    """Each integration: its mode (off / mock / real), whether it works, and the
    settings real mode still needs (names only, never values)."""
    return [IntegrationStatus.model_validate(item) for item in service.statuses()]


@router.post(
    "/integrations/{name}/calls",
    responses={
        403: {"description": "The integration has no such read; the refusal is recorded"},
        404: {"description": "No such integration"},
        409: {"description": "The integration is off or not configured"},
    },
)
def call_integration(
    name: Annotated[str, Path(max_length=20)], data: IntegrationCallCreate, service: Service
) -> McpToolCallRead:
    """One read, as an engineer's check. Recorded, redacted and audited like an
    MCP tool call; a failed read comes back with status "failed"."""
    call = service.call(name, data.operation, data.arguments)
    if call.status == McpCallStatus.REFUSED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Refused (call {call.id}): {call.error}")
    return McpToolCallRead.model_validate(call)


@router.post(
    "/incidents/{incident_id}/integrations/{name}",
    responses={
        404: {"description": "No such incident or integration"},
        409: {"description": "The integration is off or not configured"},
    },
)
def incident_reads(
    incident_id: Annotated[int, Path(ge=1, le=2_147_483_647)],
    name: Annotated[str, Path(max_length=20)],
    service: Service,
) -> list[McpToolCallRead]:
    """Run the reads the integration plans for this incident, e.g. "related Jira
    issues": the same reads an investigation makes. Each is recorded and citable."""
    return [
        McpToolCallRead.model_validate(call) for call in service.incident_reads(name, incident_id)
    ]
