"""Dependencies shared by the routes."""

from typing import Annotated, cast

from fastapi import Depends, Request

from dataguia.container import Container
from dataguia.storage.demo import is_demo
from dataguia.storage.workspace import InvalidCompanyIdError, Workspace

LOCAL_USER = "local"
"""Without a login (the app on your own computer), every action is recorded under this name."""


def get_container(request: Request) -> Container:
    """Return the services built when the app started."""
    return cast(Container, request.app.state.container)


ContainerDep = Annotated[Container, Depends(get_container)]


def get_company(company_id: str, container: ContainerDep) -> str:
    """Check the company ID of the URL. Phase 6 will also check the user's permissions."""
    # In the public demo only the temporary companies it hands out exist.
    if container.settings.demo.enabled and not is_demo(company_id):
        raise InvalidCompanyIdError(company_id)
    workspace: Workspace = container.workspace(company_id)
    return workspace.company_id


CompanyDep = Annotated[str, Depends(get_company)]


def get_user(request: Request) -> str:
    """Who is acting, for the audit log: the session's user, set by the login check."""
    return str(getattr(request.state, "user", LOCAL_USER))


UserDep = Annotated[str, Depends(get_user)]
