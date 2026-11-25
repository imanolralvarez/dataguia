"""Routes of the review of every table and the single apply."""

import datetime as dt

from fastapi import APIRouter
from pydantic import BaseModel

from dataguia.api.deps import LOCAL_USER, CompanyDep, ContainerDep
from dataguia.modeling.review_models import ApplyResult, Review

router = APIRouter(prefix="/companies/{company_id}", tags=["review"])


class ApplyRequest(BaseModel):
    """Day of the stock count. Without it, the day the file was uploaded."""

    stock_date: dt.date | None = None


@router.get("/review")
def review(company_id: CompanyDep, container: ContainerDep) -> Review:
    """Gather everything the user has to decide. Changes nothing."""
    return container.review.review(company_id)


@router.post("/apply")
def apply(company_id: CompanyDep, request: ApplyRequest, container: ContainerDep) -> ApplyResult:
    """Create the clean tables and the model with what the user approved."""
    return container.review.apply(company_id, LOCAL_USER, request.stock_date)
