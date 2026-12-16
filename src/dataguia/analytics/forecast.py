"""How much the business will sell next month, with an honest range.

Two simple methods, checked against the past before trusting them (a backtest):

- ``average``: the average of the last 3 months.
- ``last_year``: the same month a year before, grown or shrunk like the last 3 months
  against the same 3 months of that year. Needs 15 months.

Each method predicts every past month it can, as if that month hadn't happened yet.
The one that missed less wins, and how much it missed on average is the range. With
fewer than 4 finished months there is nothing to check it against: no forecast.
"""

import datetime as dt
from collections.abc import Callable, Sequence
from typing import Literal

from pydantic import BaseModel

from dataguia.modeling.charts import ChartData

WINDOW = 3
SEASON = 12
MIN_MONTHS = WINDOW + 1
CLOSED_DAYS = 3
"""Days without sales a past month may end with: a Sunday, a holiday, a long weekend.
More than that and the file was probably taken before the month ended."""
Method = Literal["average", "last_year"]


class Forecast(BaseModel):
    """Next month's sales. Texts are ``forecast.*``."""

    month: str
    """YYYY-MM."""
    value: float
    low: float
    high: float
    error: float
    """How much it missed on average when tried on past months (0.1 = 10 %)."""
    method: Method
    tested: int
    """How many past months it was tried on."""


def _month(label: str) -> dt.date:
    return dt.datetime.strptime(label, "%Y-%m").date()  # noqa: DTZ007 (a month, no time)


def _next(month: dt.date) -> dt.date:
    return (month + dt.timedelta(days=32)).replace(day=1)


def month_finished(day: dt.date, today: dt.date | None = None) -> bool:
    """Whether the month of the last sale is over. A shop may be closed on its last days,
    so once the month has passed it counts without a sale on the very last one."""
    after = _next(day.replace(day=1))
    missing = (after - day).days - 1
    return missing == 0 or (today is not None and today >= after and missing <= CLOSED_DAYS)


def monthly_series(
    chart: ChartData, today: dt.date | None = None
) -> tuple[list[float], dt.date] | None:
    """Sales of every finished month, oldest first (a month without sales is 0), and the
    month that comes next. The month still going on is left out: it isn't finished."""
    if not chart.labels:
        return None
    sales = dict(zip(chart.labels, chart.values, strict=True))
    month, last = _month(chart.labels[0]), _month(chart.labels[-1])
    if chart.last_day and not month_finished(chart.last_day, today):
        last = last.replace(day=1) - dt.timedelta(days=1)
        last = last.replace(day=1)
    series: list[float] = []
    while month <= last:
        series.append(sales.get(month.strftime("%Y-%m"), 0.0))
        month = _next(month)
    return series, month


def _average(series: Sequence[float], at: int) -> float | None:
    return sum(series[at - WINDOW : at]) / WINDOW if at >= WINDOW else None


def _last_year(series: Sequence[float], at: int) -> float | None:
    if at < SEASON + WINDOW:
        return None
    then = sum(series[at - SEASON - WINDOW : at - SEASON])
    if then <= 0:
        return None
    return series[at - SEASON] * sum(series[at - WINDOW : at]) / then


METHODS: dict[Method, Callable[[Sequence[float], int], float | None]] = {
    "average": _average,
    "last_year": _last_year,
}


def _backtest(series: Sequence[float], method: Method) -> tuple[float, int] | None:
    """Average miss of the method over the past months it can predict."""
    misses = []
    for at, actual in enumerate(series):
        guess = METHODS[method](series, at)
        if guess is not None and actual > 0:
            misses.append(abs(guess - actual) / actual)
    return (sum(misses) / len(misses), len(misses)) if misses else None


def forecast(chart: ChartData | None, today: dt.date | None = None) -> Forecast | None:
    """Next month's sales from the ``sales_by_month`` chart, or None if it can't be checked.

    ``today`` is the business's day: it says whether the last month is already over.
    """
    found = monthly_series(chart, today) if chart else None
    if found is None or len(found[0]) < MIN_MONTHS:
        return None
    series, month = found
    best: tuple[float, int, Method, float] | None = None
    for method in METHODS:
        tried = _backtest(series, method)
        value = METHODS[method](series, len(series))
        if tried is None or value is None:
            continue
        if best is None or tried[0] < best[0]:
            best = (tried[0], tried[1], method, value)
    if best is None:
        return None
    error, tested, method, value = best
    return Forecast(
        month=month.strftime("%Y-%m"),
        value=round(value, 2),
        low=round(max(value * (1 - error), 0), 2),
        high=round(value * (1 + error), 2),
        error=round(error, 4),
        method=method,
        tested=tested,
    )
