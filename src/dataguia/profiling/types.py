"""Type by majority: every value is tested against every type and the majority wins."""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from dataguia.profiling.dates import DateFormat, DayOrder, detect_day_order, parse_date
from dataguia.profiling.numbers import (
    StyleGuess,
    detect_number_style,
    has_currency_symbol,
    parse_number,
    parse_percent,
)
from dataguia.profiling.values import has_leading_zero, looks_like_code, parse_boolean

# A type that fits this share of the values, but not the threshold, is worth asking about.
UNCLEAR_MIN_RATIO = 0.5
# Excel serials look like plain numbers: they count as dates only next to real dates.
SERIAL_MIN_DATE_RATIO = 0.5
# Share of the numbers that must carry a money symbol for the column to be money.
CURRENCY_MIN_RATIO = 0.5


class ValueType(StrEnum):
    """Types a column can have."""

    BOOLEAN = "boolean"
    DATE = "date"
    INTEGER = "integer"
    DECIMAL = "decimal"
    CURRENCY = "currency"
    PERCENT = "percent"
    CODE = "code"
    TEXT = "text"


NUMERIC_TYPES = frozenset({ValueType.INTEGER, ValueType.DECIMAL, ValueType.CURRENCY})

# When several types pass the threshold, the most specific one wins.
_PRIORITY = (
    ValueType.BOOLEAN,
    ValueType.DATE,
    ValueType.PERCENT,
    ValueType.INTEGER,
    ValueType.DECIMAL,
    ValueType.CURRENCY,
    ValueType.CODE,
)


@dataclass(frozen=True)
class TypeVote:
    """Result of the vote."""

    winner: ValueType
    candidate: ValueType
    """Best specific type, even if it didn't reach the threshold."""
    confidence: float
    total: int
    counts: dict[ValueType, int]
    unclear: bool
    number_style: StyleGuess
    day_order: DayOrder
    exceptions: list[str] = field(default_factory=list)
    exception_rows: int = 0


def fits_type(vote: TypeVote, value_type: ValueType) -> Callable[[str], bool]:
    """Return a function that tells whether a value fits a type in this column."""
    return _testers(vote.number_style, vote.day_order)[value_type]


def _is_serial(value: str) -> bool:
    parsed = parse_date(value, day_first=True)
    return parsed is not None and parsed.format is DateFormat.EXCEL_SERIAL


def _testers(style: StyleGuess, order: DayOrder) -> dict[ValueType, Callable[[str], bool]]:
    def number(value: str) -> bool:
        return parse_number(value, style.style) is not None

    def integer(value: str) -> bool:
        parsed = parse_number(value, style.style)
        return parsed is not None and parsed == int(parsed)

    return {
        ValueType.BOOLEAN: lambda v: parse_boolean(v) is not None,
        ValueType.DATE: lambda v: parse_date(v, day_first=order.day_first) is not None,
        ValueType.INTEGER: integer,
        ValueType.DECIMAL: number,
        ValueType.CURRENCY: number,
        ValueType.PERCENT: lambda v: parse_percent(v, style.style) is not None,
        ValueType.CODE: looks_like_code,
        ValueType.TEXT: lambda _: True,
    }


def _count(values: Counter[str], test: Callable[[str], bool]) -> int:
    return sum(times for value, times in values.items() if test(value))


def vote_type(values: Iterable[str | None], threshold: float) -> TypeVote:
    """Decide the type of a column. Empty cells don't vote."""
    present = Counter(v.strip() for v in values if v is not None and v.strip())
    total = sum(present.values())
    style = detect_number_style(present)
    order = detect_day_order(present)
    testers = _testers(style, order)
    counts = {value_type: _count(present, test) for value_type, test in testers.items()}

    serials = _count(present, _is_serial)
    if counts[ValueType.DATE] - serials < total * SERIAL_MIN_DATE_RATIO:
        counts[ValueType.DATE] -= serials
    zeros = _count(present, has_leading_zero)
    if zeros:
        # Digit-only values next to "0012" belong to the same kind of code.
        digits = _count(present, str.isdigit)
        plain = _count(present, lambda v: v.isdigit() and not looks_like_code(v))
        counts[ValueType.CODE] += plain if digits else 0
        for value_type in NUMERIC_TYPES:
            counts[value_type] = 0
    symbols = _count(present, lambda v: has_currency_symbol(v) and testers[ValueType.DECIMAL](v))
    is_money = symbols > 0 and symbols >= counts[ValueType.DECIMAL] * CURRENCY_MIN_RATIO

    def choose(minimum: float) -> ValueType | None:
        for value_type in _PRIORITY:
            if counts[value_type] and counts[value_type] >= total * minimum:
                if is_money and value_type in NUMERIC_TYPES:
                    return ValueType.CURRENCY
                return value_type
        return None

    winner = choose(threshold) or ValueType.TEXT
    # An integer column with some decimals is decimal, not "integers with mistakes".
    if winner is ValueType.INTEGER and counts[ValueType.DECIMAL] > counts[ValueType.INTEGER]:
        winner = ValueType.DECIMAL
    candidate = winner if winner is not ValueType.TEXT else choose(UNCLEAR_MIN_RATIO)
    if candidate is ValueType.INTEGER and counts[ValueType.DECIMAL] > counts[ValueType.INTEGER]:
        candidate = ValueType.DECIMAL

    # Once the column is a code, "1200" next to "0012" is not an exception.
    fits = testers[winner]
    exceptions = (
        {}
        if winner is ValueType.CODE and zeros
        else {value: times for value, times in present.items() if not fits(value)}
    )
    confident_count = counts[winner]
    return TypeVote(
        winner=winner,
        candidate=candidate or ValueType.TEXT,
        confidence=round(confident_count / total, 4) if total else 0.0,
        total=total,
        counts=counts,
        unclear=winner is ValueType.TEXT
        and candidate not in (None, ValueType.TEXT, ValueType.CODE),
        number_style=style,
        day_order=order,
        exceptions=sorted(exceptions),
        exception_rows=sum(exceptions.values()),
    )
