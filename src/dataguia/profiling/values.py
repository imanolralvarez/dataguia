"""Small helpers about single values."""

import re
import unicodedata
from functools import lru_cache

CACHE_SIZE = 100_000
"""How many different values the parsers remember."""

TRUE_WORDS = ("sí", "si", "s", "yes", "y", "true", "verdadero", "t")
FALSE_WORDS = ("no", "n", "false", "falso", "f")

_LEADING_ZERO = re.compile(r"0[0-9]+")
_CODE = re.compile(r"(?=.*[0-9])[A-Za-z0-9]+([-_/.][A-Za-z0-9]+)*")
_HAS_LETTER_OR_SEPARATOR = re.compile(r"[A-Za-z\-_/]")


def is_blank(value: str | None) -> bool:
    """Tell whether the cell is empty or only has spaces."""
    return value is None or not value.strip()


def parse_boolean(text: str) -> bool | None:
    """Read yes/no in Spanish or English."""
    word = text.strip().lower()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    return None


def has_leading_zero(text: str) -> bool:
    """Tell whether it is a digit-only code whose leading zeros matter."""
    return bool(_LEADING_ZERO.fullmatch(text.strip()))


def looks_like_code(text: str) -> bool:
    """Tell whether it looks like ``A-001`` or ``0012``, and not like a plain number."""
    clean = text.strip()
    if not _CODE.fullmatch(clean):
        return False
    return bool(_HAS_LETTER_OR_SEPARATOR.search(clean)) or has_leading_zero(clean)


# Columns repeat the same values a lot, so remembering results saves most of the work.
@lru_cache(maxsize=CACHE_SIZE)
def normalize_text(text: str) -> str:
    """Lowercase, without accents and with single spaces. Used only to compare."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.split())
