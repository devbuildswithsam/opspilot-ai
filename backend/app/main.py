"""FastAPI application entry point.

Run locally:  uv run uvicorn app.main:app --reload
"""

from fastapi import FastAPI

from app import __version__
from app.api import health
from app.core.config import get_settings


def create_app() -> FastAPI:
    """Build and configure the FastAPI app.

    An "app factory" (a function that returns a new app) lets tests create a
    fresh app, and keeps all wiring (routes, settings) in one obvious place.
    """
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=__version__)

    # Every route lives under /api so the frontend can proxy one prefix.
    app.include_router(health.router, prefix="/api")

    return app


# The object uvicorn serves ("app.main:app" = module app.main, variable app).
app = create_app()
