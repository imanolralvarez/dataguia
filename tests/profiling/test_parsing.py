"""Parsing of single values: numbers, dates and yes/no."""

import datetime as dt
from decimal import Decimal

import pytest

from dataguia.profiling.dates import DateFormat, detect_day_order, parse_date
from dataguia.profiling.numbers import (
    NumberStyle,
    detect_number_style,
    has_currency_symbol,
    parse_number,
    parse_percent,
)
from dataguia.profiling.values import parse_boolean

P, C = NumberStyle.POINT, NumberStyle.COMMA


@pytest.mark.parametrize(
    ("text", "style", "expected"),
    [
        ("12", P, "12"),
        ("-12.5", P, "-12.5"),
        ("1,234.56", P, "1234.56"),
        ("1.234,56", C, "1234.56"),
        ("12,50", C, "12.50"),
        ("B/. 1,200.00", P, "1200.00"),
        ("12.50 $", P, "12.50"),
        ("$-3", P, "-3"),
        ("(25.00)", P, "-25.00"),
        ("USD 10", P, "10"),
        ("12,50", P, None),
        ("1.234,56", P, None),
        ("1,234.56", C, None),
        ("N/A", P, None),
        ("gratis", P, None),
        ("12 unidades", P, None),
        ("1e5", P, None),
        ("nan", P, None),
        ("inf", P, None),
        ("", P, None),
        ("$", P, None),
        ("٣", P, None),
    ],
)
def test_parse_number(text: str, style: NumberStyle, expected: str | None) -> None:
    assert parse_number(text, style) == (None if expected is None else Decimal(expected))


@pytest.mark.parametrize(
    ("values", "style", "mixed"),
    [
        (["1,234.56", "3.5"], P, False),
        (["1.234,56", "3,5"], C, False),
        (["1,234", "2,500"], P, False),
        (["1.50", "2.75", "3,25"], P, True),
        (["texto"], P, False),
        (["1.234.567", "2.000.000"], C, False),
    ],
)
def test_number_style(values: list[str], style: NumberStyle, mixed: bool) -> None:
    result = detect_number_style(values)
    assert (result.style, result.mixed) == (style, mixed)


def test_currency_symbol() -> None:
    assert has_currency_symbol("B/. 5")
    assert has_currency_symbol("5 USD")
    assert not has_currency_symbol("5")


@pytest.mark.parametrize(
    ("text", "expected"), [("10%", "0.1"), ("7.5 %", "0.075"), ("10", None), ("%", None)]
)
def test_percent(text: str, expected: str | None) -> None:
    assert parse_percent(text, P) == (None if expected is None else Decimal(expected))


@pytest.mark.parametrize(
    ("text", "expected", "fmt"),
    [
        ("15/03/2026", dt.date(2026, 3, 15), DateFormat.NUMERIC),
        ("5-3-2026", dt.date(2026, 3, 5), DateFormat.NUMERIC),
        ("15.03.26", dt.date(2026, 3, 15), DateFormat.NUMERIC),
        ("2026-03-15", dt.date(2026, 3, 15), DateFormat.ISO),
        ("2026/03/15 14:30:00", dt.date(2026, 3, 15), DateFormat.ISO),
        ("2026-03-15T14:30:00", dt.date(2026, 3, 15), DateFormat.ISO),
        ("15-mar-26", dt.date(2026, 3, 15), DateFormat.MONTH_NAME),
        ("15 de marzo de 2026", dt.date(2026, 3, 15), DateFormat.MONTH_NAME),
        ("3 Ene 2026", dt.date(2026, 1, 3), DateFormat.MONTH_NAME),
        ("3 January 2026", dt.date(2026, 1, 3), DateFormat.MONTH_NAME),
        ("46096", dt.date(2026, 3, 15), DateFormat.EXCEL_SERIAL),
    ],
)
def test_valid_dates(text: str, expected: dt.date, fmt: DateFormat) -> None:
    parsed = parse_date(text, day_first=True)
    assert parsed is not None
    assert (parsed.date, parsed.format) == (expected, fmt)


@pytest.mark.parametrize(
    "text", ["31/02/2026", "2026-13-01", "15/15/2026", "hola", "", "12", "1234567", "3 xyz 2026"]
)
def test_invalid_dates(text: str) -> None:
    assert parse_date(text, day_first=True) is None


def test_month_first() -> None:
    parsed = parse_date("03/15/2026", day_first=False)
    assert parsed is not None
    assert parsed.date == dt.date(2026, 3, 15)
    assert parse_date("03/15/2026", day_first=True) is None


@pytest.mark.parametrize(
    ("values", "day_first", "ambiguous"),
    [
        (["15/03/2026", "05/04/2026"], True, False),
        (["03/15/2026", "05/04/2026"], False, False),
        (["01/02/2026", "05/04/2026"], True, True),
        (["15/03/2026", "03/15/2026"], True, True),
        (["2026-03-15"], True, False),
        (["05/05/2026"], True, False),
    ],
)
def test_day_order(values: list[str], day_first: bool, ambiguous: bool) -> None:
    order = detect_day_order(values)
    assert (order.day_first, order.ambiguous) == (day_first, ambiguous)


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Sí", True), ("si", True), ("YES", True), ("No", False), ("FALSO", False), ("tal vez", None)],
)
def test_boolean(text: str, expected: bool | None) -> None:
    assert parse_boolean(text) is expected
