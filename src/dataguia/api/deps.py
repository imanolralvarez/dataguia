"""Dependencies shared by the routes."""

from typing import Annotated, cast

from fastapi import Depends, Request

from dataguia.container import Container
from dataguia.storage.workspace import Workspace

LOCAL_USER = "local"
"""Until accounts exist (phase 6), every action is recorded under this name."""


def get_container(request: Request) -> Container:
    """Return the services built when the app started."""
    return cast(Container, request.app.state.container)


ContainerDep = Annotated[Container, Depends(get_container)]


def get_company(company_id: str, container: ContainerDep) -> str:
    """Check the company ID of the URL. Phase 6 will also check the user's permissions."""
    workspace: Workspace = container.workspace(company_id)
    return workspace.company_id


CompanyDep = Annotated[str, Depends(get_company)]
