"""How the last month went against the one before, fairly.

If the data ends before the month does, comparing totals would always say sales
fell. Then the comparison uses the daily pace: sales per day of the last month,
up to its last day with data, against sales per day of the whole month before.
"""

import calendar
import datetime as dt

from pydantic import BaseModel

from dataguia.modeling.charts import ChartData


class MonthChange(BaseModel):
    """The change and what it compares. ``until_day`` is set for an unfinished month."""

    ratio: float
    month: str
    before: str
    until_day: int | None = None


def _days_in(label: str) -> int:
    year, month = (int(part) for part in label.split("-"))
    return calendar.monthrange(year, month)[1]


def month_change(months: ChartData | None, today: dt.date | None = None) -> MonthChange | None:
    """The last month against the one before, or None if there is nothing to compare.

    A month is unfinished only while it is still going on (``today`` is in it): data
    that simply stops on the 30th of a past month is compared by its total.
    """
    if months is None or len(months.values) < 2:
        return None
    before, last = months.values[-2], months.values[-1]
    if before <= 0:
        return None
    label, before_label = months.labels[-1], months.labels[-2]
    day = months.last_day
    current = today is None or (
        day is not None and (today.year, today.month) == (day.year, day.month)
    )
    unfinished = (
        day is not None
        and current
        and f"{day.year:04d}-{day.month:02d}" == label
        and day.day < _days_in(label)
    )
    if unfinished and day is not None:
        pace = last / day.day
        pace_before = before / _days_in(before_label)
        return MonthChange(
            ratio=pace / pace_before - 1, month=label, before=before_label, until_day=day.day
        )
    return MonthChange(ratio=(last - before) / before, month=label, before=before_label)
