"""Routes of the client's profile: the name and color of their report."""

from fastapi import APIRouter

from dataguia.api.deps import CompanyDep, ContainerDep, UserDep
from dataguia.storage.profile import Profile

router = APIRouter(prefix="/companies/{company_id}/profile", tags=["profile"])


@router.get("")
def get_profile(company_id: CompanyDep, container: ContainerDep) -> Profile | None:
    """The profile, or null if it was never saved."""
    return container.profiles.get(company_id)


@router.put("", status_code=204)
def save_profile(
    company_id: CompanyDep, profile: Profile, container: ContainerDep, user: UserDep
) -> None:
    """Save the name and color of the report."""
    container.profiles.save(company_id, user, profile)
