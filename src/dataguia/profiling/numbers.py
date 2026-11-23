"""Numbers written by people: money symbols, thousands and decimal separators."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from functools import lru_cache

from dataguia.profiling.values import CACHE_SIZE

# The same patterns are used in SQL (see validation/fixes.py), so both sides agree.
SYMBOLS_PATTERN = r"B/\.|US\$|USD|PAB|EUR|\$|€|\s"
POINT_PATTERN = r"[+-]?([0-9]+|[0-9]{1,3}(,[0-9]{3})+)(\.[0-9]+)?"
COMMA_PATTERN = r"[+-]?([0-9]+|[0-9]{1,3}(\.[0-9]{3})+)(,[0-9]+)?"
PARENTHESES_PATTERN = r"\(.+\)"

_SYMBOLS = re.compile(SYMBOLS_PATTERN, re.IGNORECASE)
_PARENTHESES = re.compile(PARENTHESES_PATTERN)


class NumberStyle(StrEnum):
    """Which character separates the decimals."""

    POINT = "point"  # 1,234.56 (Panama)
    COMMA = "comma"  # 1.234,56


_PATTERNS = {
    NumberStyle.POINT: re.compile(POINT_PATTERN),
    NumberStyle.COMMA: re.compile(COMMA_PATTERN),
}


@dataclass(frozen=True)
class StyleGuess:
    """Dominant number style of a column, and whether both styles appear."""

    style: NumberStyle
    mixed: bool


def has_currency_symbol(text: str) -> bool:
    """Tell whether the value has a money symbol."""
    match = _SYMBOLS.search(text.replace(" ", ""))
    return match is not None


# Columns repeat the same values a lot, so remembering results saves most of the work.
@lru_cache(maxsize=CACHE_SIZE)
def parse_number(text: str, style: NumberStyle) -> Decimal | None:
    """Read a number, or return ``None``. Accounting negatives like ``(25.00)`` work."""
    clean = text.strip()
    negative = bool(_PARENTHESES.fullmatch(clean))
    if negative:
        clean = clean[1:-1]
    clean = _SYMBOLS.sub("", clean)
    if not _PATTERNS[style].fullmatch(clean):
        return None
    if style is NumberStyle.POINT:
        clean = clean.replace(",", "")
    else:
        clean = clean.replace(".", "").replace(",", ".")
    number = Decimal(clean)
    return -number if negative else number


def parse_percent(text: str, style: NumberStyle) -> Decimal | None:
    """Read ``10%`` as ``0.1``. Values without the symbol are not percentages."""
    clean = text.strip()
    if not clean.endswith("%"):
        return None
    number = parse_number(clean[:-1], style)
    return None if number is None else number / 100


def _style_evidence(text: str) -> NumberStyle | None:
    """Style proven by a single value, or ``None`` when it could be either."""
    clean = _SYMBOLS.sub("", text.strip()).strip("()%+-")
    fits = [style for style, pattern in _PATTERNS.items() if pattern.fullmatch(clean)]
    return fits[0] if len(fits) == 1 else None


def detect_number_style(values: Iterable[str]) -> StyleGuess:
    """Find the dominant style. Without evidence, the Panama format is assumed."""
    evidence = [_style_evidence(value) for value in values]
    point, comma = evidence.count(NumberStyle.POINT), evidence.count(NumberStyle.COMMA)
    style = NumberStyle.COMMA if comma > point else NumberStyle.POINT
    return StyleGuess(style, mixed=point > 0 and comma > 0)
