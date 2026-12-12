"""The client's profile: the name and the color their report carries.

Only a name and one color of a fixed list: no pictures are uploaded, so nothing from
outside ever enters the report.
"""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from dataguia.audit.log import AuditLog
from dataguia.storage.metadata import CompanyProfile

BRAND_COLORS = ("#0B6E79", "#4263EB", "#2F9E44", "#C2571A", "#AE3EC9", "#1B2733")
"""Petrol, blue, green, orange, purple and charcoal. All dark enough for white letters."""

MAX_NAME = 80


def _one_space(value: object) -> object:
    return " ".join(value.split()) if isinstance(value, str) else value


def brand_color(value: str) -> str:
    """Only colors of the list: the value goes into the report's CSS."""
    if value not in BRAND_COLORS:
        msg = "color must be one of the brand colors"
        raise ValueError(msg)
    return value


class Profile(BaseModel):
    """How the business is called in its report, and its color."""

    model_config = ConfigDict(frozen=True)

    name: Annotated[
        str,
        BeforeValidator(_one_space),
        StringConstraints(min_length=1, max_length=MAX_NAME),
    ]
    color: Annotated[str, AfterValidator(brand_color)]


class ProfileService:
    """Reads and saves the profile of a company."""

    def __init__(self, sessions: sessionmaker[Session], audit: AuditLog) -> None:
        self._sessions = sessions
        self._audit = audit

    def get(self, company_id: str) -> Profile | None:
        """The profile, or None if it was never saved."""
        with self._sessions() as session:
            row = session.scalar(
                select(CompanyProfile).where(CompanyProfile.company_id == company_id)
            )
            return Profile(name=row.name, color=row.color) if row else None

    def save(self, company_id: str, user: str, profile: Profile) -> None:
        """Replace the profile, and say so in the audit log."""
        with self._sessions.begin() as session:
            row = session.scalar(
                select(CompanyProfile).where(CompanyProfile.company_id == company_id)
            )
            if row is None:
                session.add(CompanyProfile(company_id=company_id, **profile.model_dump()))
            else:
                row.name, row.color = profile.name, profile.color
            self._audit.record(
                session, company_id, user, "profile_saved", None, **profile.model_dump()
            )
