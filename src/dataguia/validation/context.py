"""The table under validation, plus helpers every rule needs."""

import datetime as dt
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass

from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.dates import ParsedDate, parse_date
from dataguia.profiling.numbers import parse_number
from dataguia.profiling.types import NUMERIC_TYPES, ValueType
from dataguia.validation.models import Example, Finding, ValidationConfig

Cell = tuple[int, str]
"""Row number and text of a non-empty cell."""


@dataclass(frozen=True)
class TableContext:
    """Everything a rule can look at. Rules never change it."""

    profiles: Sequence[ColumnProfile]
    data: Mapping[str, Sequence[str | None]]
    row_numbers: Sequence[int]
    config: ValidationConfig
    today: dt.date

    def cells(self, column: str) -> Iterator[Cell]:
        """Non-empty cells of a column with their row numbers."""
        for row, value in zip(self.row_numbers, self.data[column], strict=True):
            if value is not None and value.strip():
                yield row, value

    def by_concept(self, *names: str) -> list[ColumnProfile]:
        """Columns whose name matches any of the concepts."""
        return [p for p in self.profiles if p.concept and p.concept.name in names]

    def numbers(self, profile: ColumnProfile) -> list[tuple[int, str, float]]:
        """Row, text and number of each readable number in the column."""
        style = profile.vote.number_style.style
        return [
            (row, text, float(number))
            for row, text in self.cells(profile.name)
            if (number := parse_number(text, style)) is not None
        ]

    def dates(self, profile: ColumnProfile) -> list[tuple[int, str, ParsedDate]]:
        """Row, text and date of each readable date in the column."""
        day_first = profile.vote.day_order.day_first
        return [
            (row, text, parsed)
            for row, text in self.cells(profile.name)
            if (parsed := parse_date(text, day_first=day_first)) is not None
        ]

    def numeric_profiles(self) -> list[ColumnProfile]:
        """Columns that hold numbers."""
        return [p for p in self.profiles if p.final_type in NUMERIC_TYPES]

    def date_profiles(self) -> list[ColumnProfile]:
        """Columns that hold dates."""
        return [p for p in self.profiles if p.final_type is ValueType.DATE]

    def examples(self, cells: Iterable[Cell]) -> list[Example]:
        """First examples, without repeating the same value."""
        seen: dict[str, Example] = {}
        for row, value in cells:
            seen.setdefault(value, Example(row=row, value=value))
            if len(seen) >= self.config.max_examples:
                break
        return list(seen.values())


Rule = Callable[[TableContext], list[Finding]]


def display_name(profile: ColumnProfile) -> str:
    """Name the user knows."""
    return profile.original or profile.name
