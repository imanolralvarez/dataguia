"""Route about personal data in the uploaded files."""

from fastapi import APIRouter

from dataguia.api.deps import CompanyDep, ContainerDep
from dataguia.privacy import PersonalColumns, personal_columns

router = APIRouter(prefix="/companies/{company_id}", tags=["privacy"])


@router.get("/personal-data")
def personal_data(company_id: CompanyDep, container: ContainerDep) -> list[PersonalColumns]:
    """The columns that look like data about people: names of columns, no values."""
    return personal_columns(container.uploads, container.cleaning, company_id)
