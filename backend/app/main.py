"""FastAPI application entry point.

Run locally:  uv run uvicorn app.main:app --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app import __version__
from app.api import (
    actions,
    auth,
    documents,
    error_groups,
    evidence,
    feedback,
    health,
    incidents,
    integrations,
    investigations,
    jobs,
    knowledge,
    logs,
    mcp_tools,
    root_causes,
    similar_incidents,
    timeline_markers,
    users,
)
from app.api.security import authenticate
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.db.session import get_sessionmaker
from app.services.auth_service import AuthService
from app.services.reembed_service import log_index_status


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Runs once at startup: log whether the knowledge index matches the embedding
    settings (OPS-43). It only reports; the rebuild is started explicitly
    (python -m app.scripts.reembed --start or POST /api/knowledge/reembed).

    With sign-in on and no users yet, it also creates the first admin from
    OPSPILOT_ADMIN_EMAIL / OPSPILOT_ADMIN_PASSWORD (OPS-85)."""
    with get_sessionmaker()() as session:
        log_index_status(session)
        AuthService(session).bootstrap_admin()
    yield


def create_app() -> FastAPI:
    """Build and configure the FastAPI app.

    An "app factory" (a function that returns a new app) lets tests create a
    fresh app, and keeps all wiring (routes, settings) in one obvious place.
    """
    settings = get_settings()
    # dependencies=[...]: the sign-in check runs before *every* route (OPS-85).
    # Routes marked @public (health, sign-in, the Grafana webhook) let anyone in.
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        dependencies=[Depends(authenticate)],
    )

    # Every route lives under /api so the frontend can proxy one prefix.
    app.include_router(health.router, prefix="/api")
    app.include_router(auth.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    app.include_router(incidents.router, prefix="/api")
    app.include_router(logs.router, prefix="/api")
    app.include_router(error_groups.router, prefix="/api")
    app.include_router(evidence.router, prefix="/api")
    app.include_router(timeline_markers.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(investigations.router, prefix="/api")
    app.include_router(root_causes.router, prefix="/api")
    app.include_router(actions.router, prefix="/api")
    app.include_router(feedback.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    app.include_router(knowledge.router, prefix="/api")
    app.include_router(similar_incidents.router, prefix="/api")
    app.include_router(mcp_tools.router, prefix="/api")
    app.include_router(integrations.router, prefix="/api")

    # Turn service errors (NotFoundError, RuleViolation, RequestRejected) into responses.
    register_error_handlers(app)

    return app


# The object uvicorn serves ("app.main:app" = module app.main, variable app).
app = create_app()
