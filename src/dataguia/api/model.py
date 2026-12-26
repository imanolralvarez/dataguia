"""Routes of the gold layer: connections, build, tests, metrics and dictionary."""

import datetime as dt

from fastapi import APIRouter
from pydantic import BaseModel

from dataguia.api.deps import CompanyDep, ContainerDep, UserDep
from dataguia.modeling.gold_models import (
    ControlRequest,
    ModelStatus,
    MonthRequest,
    RelationRequest,
)

router = APIRouter(prefix="/companies/{company_id}/model", tags=["model"])


class BuildRequest(BaseModel):
    """Day of the stock count. Without it, the day the file was uploaded."""

    stock_date: dt.date | None = None


@router.get("")
def model_status(company_id: CompanyDep, container: ContainerDep) -> ModelStatus:
    """Say what is ready, what is missing and how the last build went."""
    return container.gold.status(company_id)


@router.put("/relations", status_code=204)
def decide_relation(
    company_id: CompanyDep, request: RelationRequest, container: ContainerDep, user: UserDep
) -> None:
    """Confirm or reject a connection between two tables."""
    container.gold.decide_relation(company_id, user, request)


@router.put("/months", status_code=204)
def decide_months(
    company_id: CompanyDep, request: MonthRequest, container: ContainerDep, user: UserDep
) -> None:
    """Say whether a newer load replaces the days it shares with an older one, or adds."""
    container.gold.decide_months(company_id, user, request)


@router.put("/control", status_code=204)
def note_control(
    company_id: CompanyDep, request: ControlRequest, container: ContainerDep, user: UserDep
) -> None:
    """Write down what the client's own register says a month sold, to compare it."""
    container.gold.note_control(company_id, user, request)


@router.post("/build")
def build_model(
    company_id: CompanyDep, request: BuildRequest, container: ContainerDep, user: UserDep
) -> ModelStatus:
    """Build, test and publish the gold layer."""
    status = container.gold.build(company_id, user, request.stock_date)
    container.closing.finish(company_id, user, status)
    return status
