"""Profile of a column: what it has, what type it is and whether that makes sense."""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from dataguia.profiling.concepts import Concept, concept_named, find_concept
from dataguia.profiling.dates import parse_date
from dataguia.profiling.numbers import parse_number, parse_percent
from dataguia.profiling.types import NUMERIC_TYPES, TypeVote, ValueType, vote_type
from dataguia.profiling.values import is_blank

TOP_VALUES = 5

# Majority types that satisfy each expected type.
# "#1001": how online stores write an order number, whatever the column is called.
_ORDER_NUMBER = re.compile(r"#\s?\d+")


def _looks_like_orders(values: Sequence[str], threshold: float) -> bool:
    return bool(values) and (
        sum(bool(_ORDER_NUMBER.fullmatch(v.strip())) for v in values) >= len(values) * threshold
    )


_COMPATIBLE: dict[ValueType, frozenset[ValueType]] = {
    ValueType.DECIMAL: NUMERIC_TYPES | {ValueType.PERCENT},
    ValueType.PERCENT: NUMERIC_TYPES | {ValueType.PERCENT},
    # A code can have any content; it is always kept as text.
    ValueType.CODE: frozenset(ValueType),
    ValueType.TEXT: frozenset(ValueType),
    ValueType.DATE: frozenset({ValueType.DATE}),
    ValueType.BOOLEAN: frozenset({ValueType.BOOLEAN, ValueType.INTEGER}),
}


@dataclass(frozen=True)
class ValueCount:
    """A value and how many times it appears."""

    value: str
    count: int


@dataclass(frozen=True)
class ColumnProfile:
    """Everything known about a column."""

    name: str
    original: str | None
    rows: int
    nulls: int
    distinct: int
    minimum: str | None
    maximum: str | None
    top_values: list[ValueCount]
    vote: TypeVote
    concept: Concept | None
    final_type: ValueType
    conflicts: bool
    """The name promises one type and the content has another."""

    @property
    def null_ratio(self) -> float:
        """Share of empty cells."""
        return round(self.nulls / self.rows, 4) if self.rows else 0.0


def _range(values: list[str], final: ValueType, vote: TypeVote) -> tuple[str, str] | None:
    """Smallest and largest value, compared as what they are and not as text."""
    style, day_first = vote.number_style.style, vote.day_order.day_first
    if final in NUMERIC_TYPES:
        numbers = [n for v in values if (n := parse_number(v, style)) is not None]
        return (f"{min(numbers):f}", f"{max(numbers):f}") if numbers else None
    if final is ValueType.PERCENT:
        ratios = [n for v in values if (n := parse_percent(v, style)) is not None]
        return (f"{min(ratios):f}", f"{max(ratios):f}") if ratios else None
    if final is ValueType.DATE:
        dates = [d.date for v in values if (d := parse_date(v, day_first=day_first))]
        return (min(dates).isoformat(), max(dates).isoformat()) if dates else None
    return (min(values), max(values)) if values else None


def profile_column(
    name: str, original: str | None, values: Sequence[str | None], threshold: float
) -> ColumnProfile:
    """Build the profile of a column of raw text."""
    present = [v for v in values if v is not None and not is_blank(v)]
    counts = Counter(present)
    vote = vote_type(values, threshold)
    concept = find_concept(name)
    if (concept is None or concept.type is ValueType.TEXT) and _looks_like_orders(
        present, threshold
    ):
        concept = concept_named("invoice")
    final = vote.winner
    if concept and concept.type in (ValueType.CODE, ValueType.TEXT):
        # Leading zeros matter in codes, and a name with digits is still a name.
        final = concept.type
    conflicts = (
        concept is not None
        and vote.total > 0
        and not vote.unclear
        and vote.winner not in _COMPATIBLE[concept.type]
    )
    limits = _range(list(counts), final, vote)
    return ColumnProfile(
        name=name,
        original=original,
        rows=len(values),
        nulls=len(values) - len(present),
        distinct=len(counts),
        minimum=limits[0] if limits else None,
        maximum=limits[1] if limits else None,
        top_values=[ValueCount(v, n) for v, n in counts.most_common(TOP_VALUES)],
        vote=vote,
        concept=concept,
        final_type=final,
        conflicts=conflicts,
    )
