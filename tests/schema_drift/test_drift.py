"""Fingerprint of a source, changes between loads, and months that can be joined."""

import datetime as dt

from dataguia.ingestion.models import ColumnName
from dataguia.schema_drift.drift import compare
from dataguia.schema_drift.months import Overlap, Span, compatible, overlaps


def _columns(*names: str) -> list[ColumnName]:
    return [ColumnName(original=name, technical=name.lower()) for name in names]


def test_same_columns_have_no_drift() -> None:
    drift = compare(_columns("Fecha", "Total"), _columns("Fecha", "Total"))
    assert not drift.changed


def test_drift_names_the_columns_as_the_user_wrote_them() -> None:
    drift = compare(_columns("Fecha", "Vendedor", "Total"), _columns("Fecha", "Total", "Sucursal"))
    assert drift.gone == ["Vendedor"]
    assert drift.new == ["Sucursal"]
    assert drift.changed


def test_order_of_columns_is_not_a_change() -> None:
    assert not compare(_columns("Fecha", "Total"), _columns("Total", "Fecha")).changed


SALES = {"date": "fecha", "total": "total", "product": "producto"}
TYPES = {"fecha": "DATE", "total": "DECIMAL(18,2)", "producto": "VARCHAR"}


def test_months_with_the_same_meaning_join() -> None:
    assert compatible(SALES, TYPES, SALES, TYPES)


def test_whole_and_decimal_numbers_still_join() -> None:
    """One month may have only whole totals: it is still a number."""
    assert compatible(SALES, TYPES, SALES, {**TYPES, "total": "BIGINT"})


def test_a_renamed_column_does_not_join() -> None:
    other = {**SALES, "total": "importe"}
    assert not compatible(SALES, TYPES, other, {**TYPES, "importe": "DOUBLE"})


def test_a_column_that_changed_its_type_does_not_join() -> None:
    assert not compatible(SALES, TYPES, SALES, {**TYPES, "fecha": "VARCHAR"})


def test_a_column_only_one_month_has_still_joins() -> None:
    """February brings the seller; January's rows simply don't have it."""
    newer = {**SALES, "seller": "vendedor"}
    assert compatible(newer, {**TYPES, "vendedor": "VARCHAR"}, SALES, TYPES)


def _day(month: int, day: int) -> dt.date:
    return dt.date(2026, month, day)


def test_months_one_after_the_other_do_not_overlap() -> None:
    spans = [Span("enero", _day(1, 1), _day(1, 31)), Span("febrero", _day(2, 1), _day(2, 28))]
    assert overlaps(spans) == []


def test_a_corrected_file_overlaps_the_old_one() -> None:
    spans = [
        Span("febrero", _day(2, 1), _day(2, 28)),
        Span("febrero_corregido", _day(2, 10), _day(3, 5)),
    ]
    assert overlaps(spans) == [Overlap("febrero_corregido", "febrero", _day(2, 10), _day(2, 28))]


def test_every_newer_file_is_compared_with_every_older_one() -> None:
    spans = [
        Span("a", _day(1, 1), _day(1, 31)),
        Span("b", _day(1, 15), _day(2, 15)),
        Span("c", _day(1, 20), _day(1, 25)),
    ]
    assert overlaps(spans) == [
        Overlap("b", "a", _day(1, 15), _day(1, 31)),
        Overlap("c", "a", _day(1, 20), _day(1, 25)),
        Overlap("c", "b", _day(1, 20), _day(1, 25)),
    ]
