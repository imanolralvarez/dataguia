"""Comparing months fairly: an unfinished month is compared by its daily pace."""

import datetime as dt

from dataguia.bi.compare import month_change
from dataguia.modeling.charts import ChartData


def _months(values: list[float], last_day: dt.date | None) -> ChartData:
    labels = ["2026-01", "2026-02", "2026-03"][-len(values) :]
    return ChartData(
        id="sales_by_month",
        kind="line",
        money=True,
        labels=labels,
        values=values,
        sql="",
        last_day=last_day,
    )


def test_two_complete_months_compare_their_totals() -> None:
    change = month_change(_months([800.0, 740.0, 555.0], dt.date(2026, 3, 31)))
    assert change is not None
    assert round(change.ratio, 2) == -0.25
    assert (change.month, change.before, change.until_day) == ("2026-03", "2026-02", None)


def test_an_unfinished_month_compares_its_pace() -> None:
    """Data ends on March 10: 300 in 10 days is 30 a day, February sold 28 a day (784/28)."""
    change = month_change(_months([800.0, 784.0, 300.0], dt.date(2026, 3, 10)))
    assert change is not None
    assert round(change.ratio, 3) == round(30 / 28 - 1, 3)
    assert change.until_day == 10


def test_nothing_to_compare() -> None:
    assert month_change(None) is None
    assert month_change(_months([500.0], dt.date(2026, 3, 31))) is None
    assert month_change(_months([0.0, 500.0], dt.date(2026, 3, 31))) is None


def test_without_the_last_day_it_compares_totals_as_before() -> None:
    """Models published before this change have no last day."""
    change = month_change(_months([500.0, 600.0], None))
    assert change is not None
    assert round(change.ratio, 2) == 0.2
