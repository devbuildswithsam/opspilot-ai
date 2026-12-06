"""The sign-in check in front of every API route (OPS-85, ADR 0017).

`create_app()` adds `authenticate` as a dependency of the *whole app*, so a
new route is protected without anyone remembering to. Routes that must stay
open (health, sign-in, the Grafana webhook with its own secret) are marked
with `@public`.

With AUTH_ENABLED=false nothing is checked (the pre-P8 behaviour).

For a signed-in request it also:
- sets the request's actor (app.core.request_context), so audit events
  name the user;
- requires an `X-Requested-With` header on writes (POST, PUT, PATCH,
  DELETE). Browsers don't let another site add custom headers to a
  cross-site request, so a forged form or link can't make a change with the
  user's cookie (CSRF). The SameSite=Strict cookie is a second layer.
"""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.request_context import set_actor
from app.db.session import get_db
from app.models.user import User
from app.services.auth_service import AuthService

SESSION_COOKIE = "opspilot_session"
CSRF_HEADER = "X-Requested-With"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def public[F: Callable[..., Any]](endpoint: F) -> F:
    """Mark a route as reachable without signing in."""
    endpoint.__opspilot_public__ = True  # type: ignore[attr-defined]
    return endpoint


def is_public(request: Request) -> bool:
    route = request.scope.get("route")
    return bool(getattr(getattr(route, "endpoint", None), "__opspilot_public__", False))


def client_address(request: Request) -> str:
    if get_settings().auth_trust_x_real_ip and request.headers.get("X-Real-IP"):
        return request.headers["X-Real-IP"][:100]
    return request.client.host if request.client else "unknown"


async def authenticate(request: Request, db: Annotated[Session, Depends(get_db)]) -> None:
    # async on purpose: it runs in the request's own task, so the actor set
    # here is seen by the (sync) route, which runs in a copy of this context.
    set_actor(None)
    request.state.user = None
    if not get_settings().auth_enabled:
        return
    token = request.cookies.get(SESSION_COOKIE)
    user = await run_in_threadpool(AuthService(db).user_for_token, token) if token else None
    if user is not None:
        request.state.user = user
        set_actor(user.email)
    if is_public(request):
        return
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in first.")
    if request.method not in SAFE_METHODS and not request.headers.get(CSRF_HEADER):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Writes need the {CSRF_HEADER} header (protection against cross-site requests).",
        )


def current_user(request: Request) -> User | None:
    """The signed-in user, or None (auth off, or a public route without a session)."""
    return getattr(request.state, "user", None)
