"""The control total: does a month match what the client's own register says it sold?

The app can't know what never got into a file, such as a day left out of the export or a
second register. One number from outside can: a person types it, and it is compared with the
net sales of the month. The number stays in the audit log and is compared again every time,
so the answer is always about the numbers that are published now.
"""

import datetime as dt
from collections import Counter
from collections.abc import Collection, Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from dataguia.modeling.gold_models import ControlCheck, GoldBuildInfo
from dataguia.storage.metadata import AuditEntry

NOTED = "control_total_noted"
USUAL = 0.5
"""A weekday is usual when the shop sold on at least this share of them."""


def last_month(today: dt.date) -> str:
    """The month that just ended, as ``YYYY-MM``: the one a close is about."""
    return (today.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")


def typed_totals(session: Session, company_id: str) -> dict[str, float | None]:
    """Month -> the last total someone typed for it. An empty one cleared it."""
    query = (
        select(AuditEntry)
        .where(AuditEntry.company_id == company_id, AuditEntry.action == NOTED)
        .order_by(AuditEntry.id)
    )
    return {entry.detail["month"]: entry.detail["total"] for entry in session.scalars(query)}


def check_month(
    build: GoldBuildInfo, totals: Mapping[str, float | None], today: dt.date
) -> ControlCheck | None:
    """The month that just ended against its total, or the last one there is.

    A month still going on is left for later: the register hasn't closed it.
    """
    ended = last_month(today)
    month = ended if ended in build.by_month else max(build.by_month, default="")
    report = build.by_month.get(month, {}).get("net_sales")
    if report is None:
        return None
    return ControlCheck(
        month=month,
        report=report,
        control=totals.get(month),
        returns=build.returns.get(month, 0),
        quiet_days=[day for day in build.quiet_days if day.strftime("%Y-%m") == month],
    )


def quiet_days(days: Collection[dt.date]) -> list[dt.date]:
    """Days without a sale, between the first and the last, when the shop usually sells.

    A shop that rests on Sundays has no quiet Sundays: each weekday is judged on its own.
    """
    if not days:
        return []
    first = min(days)
    span = [first + dt.timedelta(days=i) for i in range((max(days) - first).days + 1)]
    sold = Counter(day.weekday() for day in set(days))
    every = Counter(day.weekday() for day in span)
    return [
        day
        for day in span
        if day not in days and sold[day.weekday()] >= every[day.weekday()] * USUAL
    ]
