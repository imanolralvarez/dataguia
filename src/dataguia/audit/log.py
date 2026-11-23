"""The audit log: who did what, when, and with which SQL."""

import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from dataguia.storage.metadata import AuditEntry


class AuditRecord(BaseModel):
    """An audit entry as shown to the user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: dt.datetime
    user: str
    action: str
    sql: str | None
    detail: dict[str, Any]


class AuditLog:
    """Adds and reads audit entries of a company."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def record(
        self,
        session: Session,
        company_id: str,
        user: str,
        action: str,
        sql: str | None = None,
        **detail: Any,
    ) -> None:
        """Add an entry inside the caller's transaction, so both succeed or both fail."""
        session.add(
            AuditEntry(company_id=company_id, user=user, action=action, sql=sql, detail=detail)
        )
        session.flush()

    def list(self, company_id: str) -> list[AuditRecord]:
        """Return every entry of the company, oldest first."""
        with self._sessions() as session:
            query = (
                select(AuditEntry)
                .where(AuditEntry.company_id == company_id)
                .order_by(AuditEntry.id)
            )
            return [AuditRecord.model_validate(entry) for entry in session.scalars(query)]
