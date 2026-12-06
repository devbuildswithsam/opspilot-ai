"""Sign-in routes (OPS-85): POST /api/auth/login, POST /api/auth/logout, GET /api/auth/me.

The session token goes into an HttpOnly cookie: JavaScript can't read it,
so a script injected into the page can't steal it. SameSite=Strict keeps
the browser from sending it with requests that other sites start.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.security import SESSION_COOKIE, client_address, current_user, public, role
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import Role
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    role: Role


class MeResponse(BaseModel):
    auth_enabled: bool
    user: UserOut | None
    # Sign-in is on but nobody can sign in yet: the sign-in page explains how
    # to create the first admin (OPS-87).
    needs_first_admin: bool = False


def _user_out(user) -> UserOut:
    return UserOut(id=user.id, email=user.email, display_name=user.display_name, role=user.role)


@router.post("/login", response_model=UserOut)
@public
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> UserOut:
    settings = get_settings()
    if not settings.auth_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sign-in is off (AUTH_ENABLED=false).")
    user, token = AuthService(db).login(body.email, body.password, client_address(request))
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.auth_session_hours * 3600,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="strict",
        path="/api",
    )
    return _user_out(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
@public
def logout(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        AuthService(db).logout(token)
    response.delete_cookie(SESSION_COOKIE, path="/api")


@router.get("/me", response_model=MeResponse)
@public
def me(request: Request, db: Annotated[Session, Depends(get_db)]) -> MeResponse:
    """Who is signed in. Open, so the UI can ask before showing the sign-in page."""
    user = current_user(request)
    enabled = get_settings().auth_enabled
    return MeResponse(
        auth_enabled=enabled,
        user=_user_out(user) if user else None,
        needs_first_admin=enabled and user is None and not AuthService(db).has_users(),
    )


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
@role(Role.VIEWER)  # everyone may change their own password
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> None:
    """Change your own password. All your sessions end, this one too: sign in again."""
    user = current_user(request)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sign-in is off (AUTH_ENABLED=false).")
    AuthService(db).change_own_password(user, body.current_password, body.new_password)
    response.delete_cookie(SESSION_COOKIE, path="/api")
