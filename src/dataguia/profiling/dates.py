"""Dates written by people: several formats, two languages and Excel serials."""

import datetime as dt
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from functools import lru_cache

from dataguia.profiling.values import CACHE_SIZE

# The same patterns are used in SQL (see validation/fixes.py), so both sides agree.
TIME_PATTERN = r"([ T][0-9]{1,2}:[0-9]{2}.*)?"
ISO_PATTERN = r"([0-9]{4})[-/.]([0-9]{1,2})[-/.]([0-9]{1,2})"
NUMERIC_PATTERN = r"([0-9]{1,2})[-/.]([0-9]{1,2})[-/.]([0-9]{4}|[0-9]{2})"
MONTH_NAME_PATTERN = (
    r"([0-9]{1,2})[-/ ]+(de +)?([a-z]{3})[a-z]*\.?[-/ ,]+(de +)?([0-9]{4}|[0-9]{2})"
)
SERIAL_PATTERN = r"[0-9]{5}"
SERIAL_MIN, SERIAL_MAX = 20_000, 60_000  # 1954 to 2064
EXCEL_EPOCH = dt.date(1899, 12, 30)
CENTURY_PIVOT = 69
"""Two-digit years below this one are 20xx, the rest 19xx (same rule as DuckDB)."""

MONTHS = {
    **{"ene": 1, "jan": 1, "feb": 2, "mar": 3, "abr": 4, "apr": 4, "may": 5, "jun": 6},
    **{"jul": 7, "ago": 8, "aug": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12},
    "dec": 12,
}

_ISO = re.compile(ISO_PATTERN + TIME_PATTERN)
_NUMERIC = re.compile(NUMERIC_PATTERN + TIME_PATTERN)
_MONTH_NAME = re.compile(MONTH_NAME_PATTERN + TIME_PATTERN.lower())
_SERIAL = re.compile(SERIAL_PATTERN)


class DateFormat(StrEnum):
    """Families of date formats."""

    ISO = "iso"
    NUMERIC = "numeric"
    MONTH_NAME = "month_name"
    EXCEL_SERIAL = "excel_serial"


@dataclass(frozen=True)
class ParsedDate:
    """A date and the format it was written in."""

    date: dt.date
    format: DateFormat


@dataclass(frozen=True)
class DayOrder:
    """Whether the day goes first, and whether the column proves it."""

    day_first: bool
    ambiguous: bool


def _build(year: str, month: int, day: int) -> dt.date | None:
    full_year = int(year)
    if len(year) == 2:
        full_year += 2000 if full_year < CENTURY_PIVOT else 1900
    try:
        return dt.date(full_year, month, day)
    except ValueError:
        return None


def looks_like_date(text: str) -> bool:
    """Tell whether the text has the shape of a date, even an impossible one."""
    clean = text.strip()
    return bool(_ISO.fullmatch(clean) or _NUMERIC.fullmatch(clean))


# Columns repeat the same values a lot, so remembering results saves most of the work.
@lru_cache(maxsize=CACHE_SIZE)
def parse_date(text: str, *, day_first: bool) -> ParsedDate | None:
    """Read a date, or return ``None`` if it isn't one or can't exist."""
    clean = text.strip()
    date: dt.date | None = None
    if match := _ISO.fullmatch(clean):
        date, fmt = _build(match[1], int(match[2]), int(match[3])), DateFormat.ISO
    elif match := _NUMERIC.fullmatch(clean):
        first, second = int(match[1]), int(match[2])
        day, month = (first, second) if day_first else (second, first)
        date, fmt = _build(match[3], month, day), DateFormat.NUMERIC
    elif match := _MONTH_NAME.fullmatch(_plain(clean)):
        month = MONTHS.get(match[3], 0)
        date, fmt = _build(match[5], month, int(match[1])), DateFormat.MONTH_NAME
    elif _SERIAL.fullmatch(clean) and SERIAL_MIN <= int(clean) <= SERIAL_MAX:
        date = EXCEL_EPOCH + dt.timedelta(days=int(clean))
        fmt = DateFormat.EXCEL_SERIAL
    else:
        return None
    return None if date is None else ParsedDate(date, fmt)


def _plain(text: str) -> str:
    """Lowercase without accents."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def detect_day_order(values: Iterable[str]) -> DayOrder:
    """Decide between day/month and month/day looking at values above 12.

    Panama writes day/month, so that is the default. The column is ambiguous when
    nothing proves the order, or when some values prove one and some the other.
    """
    day_first = month_first = undecided = 0
    for value in values:
        match = _NUMERIC.fullmatch(value.strip())
        if not match:
            continue
        first, second = int(match[1]), int(match[2])
        if first > 12 >= second:
            day_first += 1
        elif second > 12 >= first:
            month_first += 1
        elif first != second:
            undecided += 1
    if day_first and month_first:
        return DayOrder(day_first=day_first >= month_first, ambiguous=True)
    if month_first:
        return DayOrder(day_first=False, ambiguous=False)
    return DayOrder(day_first=True, ambiguous=not day_first and undecided > 0)
