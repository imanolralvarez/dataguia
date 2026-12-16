"""Next month's sales: only finished months, checked against the past."""

import datetime as dt

import pytest

from dataguia.analytics.forecast import forecast, monthly_series
from dataguia.modeling.charts import ChartData


def _chart(values: dict[str, float], last_day: dt.date | None = None) -> ChartData:
    return ChartData(
        id="sales_by_month",
        kind="line",
        money=True,
        labels=list(values),
        values=list(values.values()),
        sql="",
        last_day=last_day,
    )


def _months(start: str, values: list[float]) -> dict[str, float]:
    year, month = map(int, start.split("-"))
    out = {}
    for value in values:
        out[f"{year:04d}-{month:02d}"] = value
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def test_the_month_still_going_on_is_left_out_and_gaps_are_zero() -> None:
    chart = _chart({"2026-01": 10, "2026-03": 30, "2026-04": 5}, dt.date(2026, 4, 10))
    assert monthly_series(chart) == ([10, 0, 30], dt.date(2026, 4, 1))


def test_a_finished_last_month_counts() -> None:
    chart = _chart({"2026-01": 10, "2026-02": 20}, dt.date(2026, 2, 28))
    assert monthly_series(chart) == ([10, 20], dt.date(2026, 3, 1))


def test_a_shop_closed_on_the_last_day_still_finished_the_month() -> None:
    # January 31, 2027 is a Sunday: the last sale is on Saturday the 30th.
    chart = _chart({"2026-12": 10, "2027-01": 20}, dt.date(2027, 1, 30))
    assert monthly_series(chart, dt.date(2027, 2, 2)) == ([10, 20], dt.date(2027, 2, 1))
    # The same day it isn't over yet.
    assert monthly_series(chart, dt.date(2027, 1, 30)) == ([10], dt.date(2027, 1, 1))


def test_a_file_cut_before_the_end_does_not_count_as_a_whole_month() -> None:
    chart = _chart({"2026-12": 10, "2027-01": 20}, dt.date(2027, 1, 20))
    assert monthly_series(chart, dt.date(2027, 2, 2)) == ([10], dt.date(2027, 1, 1))


def test_too_little_history_gives_no_forecast() -> None:
    assert forecast(_chart(_months("2026-01", [100, 110, 120]), dt.date(2026, 3, 31))) is None
    assert forecast(None) is None


def test_steady_sales_forecast_the_average_with_its_miss_as_the_range() -> None:
    # Tried on April: 100, 110, 90 -> 100 against 120, a miss of 1/6.
    chart = _chart(_months("2026-01", [100, 110, 90, 120]), dt.date(2026, 4, 30))
    result = forecast(chart)
    assert result is not None
    assert (result.month, result.method, result.tested) == ("2026-05", "average", 1)
    assert result.value == pytest.approx(106.67)
    assert result.error == pytest.approx(0.1667)
    assert (result.low, result.high) == pytest.approx((88.89, 124.44), abs=0.01)


def test_a_seasonal_shop_is_forecast_from_last_year() -> None:
    # December sells double, two years in a row: the average would miss it badly.
    year = [100.0] * 11 + [200.0]
    chart = _chart(_months("2024-01", year + year[:11]), dt.date(2025, 11, 30))
    result = forecast(chart)
    assert result is not None
    assert (result.month, result.method) == ("2025-12", "last_year")
    assert result.value == pytest.approx(200)
    assert result.error == 0
