"""Routes of the review of every table and the single apply."""

import datetime as dt

from fastapi import APIRouter
from pydantic import BaseModel

from dataguia.api.deps import CompanyDep, ContainerDep, UserDep
from dataguia.modeling.closing import MonthClose
from dataguia.modeling.review_models import ApplyResult, Review, TableChange

router = APIRouter(prefix="/companies/{company_id}", tags=["review"])


class ApplyRequest(BaseModel):
    """What the user saw (the token of the review) and the day of the stock count.

    Without a day, it is the day the file was uploaded.
    """

    token: str
    stock_date: dt.date | None = None
    accept_safe: bool = False
    """Also approve the fixes that lose nothing and the sure connections, as listed."""


class UndoStatus(BaseModel):
    """Whether the last apply can be undone."""

    can_undo: bool


@router.get("/review")
def review(company_id: CompanyDep, container: ContainerDep) -> Review:
    """Gather everything the user has to decide. Changes nothing."""
    return container.review.review(company_id)


@router.post("/apply")
def apply(
    company_id: CompanyDep, request: ApplyRequest, container: ContainerDep, user: UserDep
) -> ApplyResult:
    """Create the clean tables and the model with what the user approved."""
    result = container.review.apply(
        company_id, user, request.stock_date, request.token, request.accept_safe
    )
    container.closing.finish(company_id, user, result.model)
    return result


@router.post("/close")
def close_month(company_id: CompanyDep, container: ContainerDep, user: UserDep) -> MonthClose:
    """Apply what the client already decided, if nothing new needs a person. Timed."""
    return container.closing.close(company_id, user)


@router.get("/review/changes")
def changes(
    company_id: CompanyDep, container: ContainerDep, accept_safe: bool = False
) -> list[TableChange]:
    """Measure what applying would change. Changes nothing."""
    return container.review.changes(company_id, accept_safe)


@router.get("/apply")
def undo_status(company_id: CompanyDep, container: ContainerDep) -> UndoStatus:
    """Say whether the last apply can be undone."""
    return UndoStatus(can_undo=container.review.can_undo(company_id))


@router.delete("/apply", status_code=204)
def undo_apply(company_id: CompanyDep, container: ContainerDep, user: UserDep) -> None:
    """Go back to how things were before the last apply."""
    container.review.undo(company_id, user)
