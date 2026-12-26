"""The operator's list of clients: one line of summary each, never their rows."""

import datetime as dt
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from dataguia.analytics.forecast import month_finished
from dataguia.modeling.control import last_month
from dataguia.modeling.gold import GoldService
from dataguia.modeling.gold_models import ControlCheck
from dataguia.storage.demo import is_demo
from dataguia.storage.metadata import AuditEntry, CompanyProfile, SourceFile
from dataguia.storage.workspace import InvalidCompanyIdError, Workspace


class ClientState(StrEnum):
    """What the operator has to do next. Its text is ``clients.state.<value>``."""

    EMPTY = "empty"
    TO_REVIEW = "to_review"
    QUESTIONS = "questions"
    OUTDATED = "outdated"
    WAITING = "waiting"
    """Up to date, but the month that just ended is not in yet: its file is awaited."""
    CUT = "cut"
    """The month that just ended is in, but its last days are missing: the file may have
    been taken before the month was over."""
    MISMATCH = "mismatch"
    """The month is in, but it doesn't match what the client's register says it sold."""
    READY = "ready"
    """The month that just ended is closed."""


class ClientSummary(BaseModel):
    """One client, as the operator's list shows it."""

    company_id: str
    name: str | None
    files: int
    last_upload: dt.datetime | None
    state: ClientState
    last_month: str | None = None
    net_sales: float | None = None
    """Net sales of the last month of the published model."""
    last_day: dt.date | None = None
    """The last day with a sale."""
    last_backup: dt.datetime | None = None
    control: ControlCheck | None = None
    """The month against the client's register."""
    last_close_minutes: float | None = None
    """How long the last month close took, from start to finish."""


class Retention(StrEnum):
    """What the age of a client's last file says about keeping its data."""

    STALE = "stale"
    """No new file for a while: if the service ended, the time to delete it is running."""
    OVERDUE = "overdue"
    """Kept longer than the agreement allows once the service ended."""


def retention(idle_days: int, stale_days: int, delete_days: int) -> Retention | None:
    """``idle_days`` since the last file. Nothing to say while files keep coming."""
    if idle_days > stale_days + delete_days:
        return Retention.OVERDUE
    if idle_days > stale_days:
        return Retention.STALE
    return None


def _valid(company_id: str) -> bool:
    try:
        Workspace(Path(), company_id)  # only checks the name, touches no disk
    except InvalidCompanyIdError:
        return False
    return not is_demo(company_id)


def _aware(moment: dt.datetime) -> dt.datetime:
    # SQLite gives back UTC times without their zone.
    return moment if moment.tzinfo else moment.replace(tzinfo=dt.UTC)


def _state(
    gold: GoldService,
    company_id: str,
    files: int,
    today: dt.date,
    last_upload: dt.datetime | None = None,
) -> tuple[ClientState, str | None, float | None, dt.date | None, ControlCheck | None]:
    if files == 0:
        return ClientState.EMPTY, None, None, None, None
    expected = last_month(today)
    status = gold.status(company_id)
    month = max(status.current.by_month, default=None) if status.current else None
    sales = status.current.by_month[month].get("net_sales") if status.current and month else None
    charts = status.current.charts if status.current else []
    last_day = next((chart.last_day for chart in charts if chart.id == "sales_by_month"), None)
    if status.current is None or any(problem.blocking for problem in status.problems):
        state = ClientState.TO_REVIEW
    elif any(overlap.add is None for overlap in status.overlaps):
        state = ClientState.QUESTIONS
    elif status.outdated or (
        # A new month that was uploaded but not applied yet: there is work, not a wait.
        last_upload and _aware(last_upload) > _aware(status.current.built_at)
    ):
        state = ClientState.OUTDATED
    elif month is None or month < expected:
        state = ClientState.WAITING
    elif month == expected and last_day and not month_finished(last_day, today):
        state = ClientState.CUT
    elif status.control and status.control.matches is False:
        state = ClientState.MISMATCH
    else:
        state = ClientState.READY
    return state, month, sales, last_day, status.control


def list_clients(
    sessions: sessionmaker[Session],
    gold: GoldService,
    today: dt.date,
    close_minutes: dict[str, float] | None = None,
) -> list[ClientSummary]:
    """Every company that uploaded a file or saved a profile, demo ones left out.

    ``today`` is the business's day: it says which month should be closed by now.
    """
    close_minutes = close_minutes or {}
    with sessions() as session:
        uploads = {
            company: (count, last)
            for company, count, last in session.execute(
                select(
                    SourceFile.company_id, func.count(), func.max(SourceFile.uploaded_at)
                ).group_by(SourceFile.company_id)
            ).all()
        }
        names = dict(session.execute(select(CompanyProfile.company_id, CompanyProfile.name)).all())
        backups = dict(
            session.execute(
                select(AuditEntry.company_id, func.max(AuditEntry.created_at))
                .where(AuditEntry.action == "backup_made")
                .group_by(AuditEntry.company_id)
            ).all()
        )
    clients = []
    for company_id in sorted(set(uploads) | set(names)):
        if not _valid(company_id):
            continue
        files, last_upload = uploads.get(company_id, (0, None))
        state, month, sales, last_day, control = _state(gold, company_id, files, today, last_upload)
        clients.append(
            ClientSummary(
                company_id=company_id,
                name=names.get(company_id),
                files=files,
                last_upload=last_upload,
                state=state,
                last_month=month,
                net_sales=sales,
                last_day=last_day,
                last_backup=backups.get(company_id),
                control=control,
                last_close_minutes=close_minutes.get(company_id),
            )
        )
    return clients
