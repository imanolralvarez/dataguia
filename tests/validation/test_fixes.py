"""The proposed SQL must do, in DuckDB, exactly what Python promised to the user."""

import datetime as dt
from decimal import Decimal

import pytest

from dataguia.profiling.dates import parse_date
from dataguia.profiling.numbers import NumberStyle, parse_number, parse_percent
from dataguia.profiling.types import ValueType
from dataguia.profiling.values import parse_boolean
from dataguia.validation import fixes
from tests.validation.helpers import column_after, run_sql

NUMBERS = [
    "12", "-12.5", "1,234.56", "1.234,56", "12,50", "B/. 1,200.00", "12.50 $", "$-3", "(25.00)",
    "USD 10", "N/A", "gratis", "12 unidades", "1e5", "nan", "inf", "", "  7  ", "$", "1.234",
    "1,234", "us$ 5", "(5", "()", "--5", "+4", "€ 3", "0.10", "10%",
]  # fmt: skip
DATES = [
    "15/03/2026", "5-3-2026", "15.03.26", "01/02/70", "2026-03-15", "2026/3/5 14:30:00",
    "2026-03-15T14:30:00", "15-mar-26", "15 de marzo de 2026", "3 Ene 2026", "3 January 2026",
    "46096", "31/02/2026", "2026-13-01", "03/25/2026", "hola", "", "12", "1234567", "3 xyz 2026",
    "19999", "60001", "30 feb 2026", "1 Dic. 2025", " 15/03/2026 ", "3 SEPT 2026",
]  # fmt: skip


@pytest.mark.parametrize("style", list(NumberStyle))
def test_decimal_conversion_matches_python(style: NumberStyle) -> None:
    sql = fixes.convert("c", ValueType.DECIMAL, style=style)
    expected = [parse_number(v, style) for v in NUMBERS]
    result = column_after({"c": list(NUMBERS)}, [sql])
    assert result == [None if n is None else float(n) for n in expected]


def test_currency_keeps_cents_exact() -> None:
    sql = fixes.convert("c", ValueType.CURRENCY, style=NumberStyle.POINT)
    assert column_after({"c": ["B/. 0.10", "$1,000.25"]}, [sql]) == [
        Decimal("0.1000"),
        Decimal("1000.2500"),
    ]


def test_integer_conversion() -> None:
    sql = fixes.convert("c", ValueType.INTEGER, style=NumberStyle.POINT)
    assert column_after({"c": ["1,200", "-3", "x"]}, [sql]) == [1200, -3, None]


def test_percent_conversion_matches_python() -> None:
    values = ["10%", "7.5 %", "10", "x%"]
    sql = fixes.convert("c", ValueType.PERCENT, style=NumberStyle.POINT)
    expected = [parse_percent(v, NumberStyle.POINT) for v in values]
    result = column_after({"c": list(values)}, [sql])
    assert result == [None if n is None else pytest.approx(float(n)) for n in expected]


@pytest.mark.parametrize("day_first", [True, False])
def test_date_conversion_matches_python(day_first: bool) -> None:
    sql = fixes.convert("c", ValueType.DATE, day_first=day_first)
    parsed = [parse_date(v, day_first=day_first) for v in DATES]
    result = column_after({"c": list(DATES)}, [sql])
    assert result == [None if p is None else p.date for p in parsed]
    assert dt.date(2026, 3, 15) in result or not day_first


def test_boolean_conversion_matches_python() -> None:
    values = ["Sí", "si", "NO", "true", "Falso", "tal vez", " yes "]
    sql = fixes.convert("c", ValueType.BOOLEAN)
    assert column_after({"c": list(values)}, [sql]) == [parse_boolean(v) for v in values]


def test_trim_spaces() -> None:
    assert column_after({"c": [" PANAMA ", "Los   Santos", "Colón", None]}, [fixes.trim("c")]) == [
        "PANAMA",
        "Los Santos",
        "Colón",
        None,
    ]


def test_unify_values_with_quotes() -> None:
    sql = fixes.unify("c", "L'Oréal", ["L'OREAL", "l'oreal"])
    assert column_after({"c": ["L'OREAL", "l'oreal", "Otro"]}, [sql]) == [
        "L'Oréal",
        "L'Oréal",
        "Otro",
    ]


def test_drop_duplicates_keeps_the_first_row_even_with_empty_cells() -> None:
    data = {"a": ["1", "1", "2", "2"], "b": ["x", "x", None, None]}
    assert run_sql(data, [fixes.drop_duplicates(["a", "b"])]) == [("1", "x"), ("2", None)]


def test_recompute_total_works_before_and_after_converting() -> None:
    data = {"cant": ["2", "3"], "precio": ["1.50", "2"], "total": ["3.00", "9.00"]}
    fix = fixes.recompute_total("cant", "precio", "total", 0.01)
    assert run_sql(data, [fix])[1][2] == "6.0"
    convert = [
        fixes.convert(c, ValueType.DECIMAL, style=NumberStyle.POINT)
        for c in ("cant", "precio", "total")
    ]
    assert run_sql(data, [*convert, fix])[1][2] == 6.0


def test_take_out_tax_works_before_and_after_converting() -> None:
    data = {
        "fila": ["1", "2", "3", "4", "5"],
        "total": ["21.40", "9.75", "-10.70", "pendiente", None],
        "itbms": ["1.40", None, "-0.70", "0.35", "0.35"],
    }
    fix = fixes.take_out_tax("total", "itbms")
    # A total that can't be read stays as it is: the answer was only about the tax.
    raw = [row[1] for row in run_sql(data, [fix])]
    assert raw == ["20.0000", "9.75", "-10.0000", "pendiente", None]
    convert = [
        fixes.convert(c, ValueType.DECIMAL, style=NumberStyle.POINT) for c in ("total", "itbms")
    ]
    assert [row[1] for row in run_sql(data, [*convert, fix])] == [20, 9.75, -10, None, None]


def test_absolute() -> None:
    assert column_after({"c": ["-2", "5", "x"]}, [fixes.absolute("c")]) == ["2.0", "5", "x"]


def test_reserved_words_are_safe_column_names() -> None:
    sql = fixes.convert("order", ValueType.INTEGER, style=NumberStyle.POINT)
    assert column_after({"order": ["5"]}, [sql, fixes.absolute("order")]) == [5]
