"""The operator's panel: every client at a glance. Never in the public demo."""

from fastapi import APIRouter

from dataguia.api.deps import ContainerDep
from dataguia.bi.clients import ClientSummary, list_clients
from dataguia.regional import local_day
from dataguia.storage.metadata import NotFoundError

router = APIRouter(prefix="/operator", tags=["operator"])


@router.get("/companies")
def companies(container: ContainerDep) -> list[ClientSummary]:
    """One line per client: its state and dates, never its rows."""
    # In the demo every visitor would see the others' companies.
    if container.settings.demo.enabled:
        raise NotFoundError("operator")
    today = local_day(timezone=container.settings.validation.timezone)
    return list_clients(
        container.sessions, container.gold, today, container.closing.last_minutes()
    )
