"""Months of the same source: whether they can be joined, and the days they share."""

import datetime as dt
from collections.abc import Mapping, Sequence
from typing import NamedTuple


def _family(sql_type: str) -> str:
    """Whole and decimal numbers are both numbers: one month may only have whole ones."""
    if sql_type.startswith(("DOUBLE", "BIGINT", "DECIMAL", "INTEGER", "FLOAT", "HUGEINT")):
        return "number"
    return sql_type


def compatible(
    concepts: Mapping[str, str],
    types: Mapping[str, str],
    other_concepts: Mapping[str, str],
    other_types: Mapping[str, str],
) -> bool:
    """Whether two clean tables can be stacked: same meaning in the same columns.

    A column only one of them has is fine (its rows simply don't have it). A meaning in
    another column, or a column whose type changed, is not: the rows would not add up.
    """
    for concept in concepts.keys() & other_concepts.keys():
        if concepts[concept] != other_concepts[concept]:
            return False
    return all(
        _family(types[name]) == _family(other_types[name]) for name in types.keys() & other_types
    )


class Span(NamedTuple):
    """First and last day of a table."""

    table: str
    first: dt.date
    last: dt.date


class Overlap(NamedTuple):
    """Days a newer table brings that an older one already had."""

    newer: str
    older: str
    first: dt.date
    last: dt.date


def overlaps(spans: Sequence[Span]) -> list[Overlap]:
    """Every pair that shares days. ``spans`` go from the oldest load to the newest."""
    found: list[Overlap] = []
    for index, newer in enumerate(spans):
        for older in spans[:index]:
            first, last = max(newer.first, older.first), min(newer.last, older.last)
            if first <= last:
                found.append(Overlap(newer.table, older.table, first, last))
    return found
