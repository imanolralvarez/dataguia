"""The operator's login. Every other route needs the token it hands out."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from dataguia.api.deps import ContainerDep
from dataguia.api.errors import error_response
from dataguia.storage.metadata import NotFoundError

router = APIRouter(prefix="/auth", tags=["auth"])
BEARER = "bearer"


class LoginStatus(BaseModel):
    """Whether this server asks for a login."""

    required: bool


class LoginRequest(BaseModel):
    """Username and password. Limits keep a huge body from reaching the slow hash."""

    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


class LoginResult(BaseModel):
    """A session token: sent back as ``Authorization: Bearer <token>``."""

    token: str
    hours: float


def bearer_token(request: Request) -> str | None:
    """The token of ``Authorization: Bearer <token>``, if there is one."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() or None if scheme.lower() == BEARER else None


def login_required(container: ContainerDep) -> bool:
    """The public demo never asks; elsewhere, only when a password hash is set."""
    return container.settings.auth.enabled and not container.settings.demo.enabled


@router.get("")
def status(container: ContainerDep) -> LoginStatus:
    """Tell the page whether to show the login form."""
    return LoginStatus(required=login_required(container))


@router.post("/login", response_model=LoginResult)
def login(request: LoginRequest, container: ContainerDep) -> LoginResult | JSONResponse:
    """Open a session. Wrong data gets 401; too many tries, 429."""
    if not login_required(container):
        raise NotFoundError("auth")
    token = container.auth.login(request.username, request.password)
    if token is None:
        return error_response(401, "login_failed")
    return LoginResult(token=token, hours=container.settings.auth.session_hours)


@router.post("/logout", status_code=204)
def logout(http: Request, container: ContainerDep) -> None:
    """Close the session of this token."""
    token = bearer_token(http)
    if token:
        container.auth.logout(token)
