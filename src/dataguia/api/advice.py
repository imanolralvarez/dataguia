"""Route of the advisor."""

from fastapi import APIRouter

from dataguia.advisor import Advice
from dataguia.api.deps import CompanyDep, ContainerDep

router = APIRouter(prefix="/companies/{company_id}", tags=["advisor"])


@router.get("/advice")
def advise(company_id: CompanyDep, container: ContainerDep) -> Advice:
    """Explain how the tables connect and what else is worth uploading."""
    return container.advisor.advise(company_id)
