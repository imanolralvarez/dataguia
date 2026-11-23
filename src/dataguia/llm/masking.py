"""Find and hide personal data before anything reaches a model."""

import re
from collections.abc import Iterable

from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.types import ValueType

MASK = "***"

# Columns that hold personal data, judging by their name.
SENSITIVE_CONCEPTS = frozenset(
    {"phone", "national_id", "email", "person_name", "customer", "seller", "address"}
)
# Share of the values that must look personal for the whole column to be hidden.
SENSITIVE_MIN_RATIO = 0.5
MAX_VALUES_CHECKED = 500

_EMAIL = r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
_PHONE = r"(?:\+?507[ -]?)?\b\d{3,4}[ -]\d{4}\b"
_NATIONAL_ID = r"\b(?:PE|E|N|\d{1,2})-\d{1,4}-\d{1,6}\b"
_CARD = r"\b\d(?:[ -]?\d){12,18}\b"
# The longest pattern goes first, so a card isn't hidden only in part.
_SENSITIVE = re.compile("|".join((_EMAIL, _CARD, _NATIONAL_ID, _PHONE)), re.IGNORECASE)

# "15-03-2026" looks like a national ID, but dates are not personal data.
_NOT_PERSONAL_TYPES = frozenset({ValueType.DATE, ValueType.BOOLEAN, ValueType.PERCENT})


def is_sensitive_column(profile: ColumnProfile, values: Iterable[str | None]) -> bool:
    """Decide by the name of the column and by its content."""
    if profile.concept and profile.concept.name in SENSITIVE_CONCEPTS:
        return True
    if profile.final_type in _NOT_PERSONAL_TYPES:
        return False
    checked = matches = 0
    for value in values:
        if value is None or not value.strip():
            continue
        checked += 1
        matches += bool(_SENSITIVE.fullmatch(value.strip()))
        if checked >= MAX_VALUES_CHECKED:
            break
    return checked > 0 and matches >= checked * SENSITIVE_MIN_RATIO


def mask_text(value: str, profile: ColumnProfile) -> str:
    """Hide personal data written inside a normal text."""
    if profile.final_type in _NOT_PERSONAL_TYPES:
        return value
    return _SENSITIVE.sub(MASK, value)
