"""Tell Spanish from English by their most common words, and find links."""

import re

from dataguia.profiling.values import normalize_text
from dataguia.settings import Locale

LANGUAGES = {Locale.ES: "Spanish", Locale.EN: "English"}
LINK = re.compile(r"https?:|www\.|\S+@\S+|\b[\w-]+\.(com|net|org|io|example)\b", re.IGNORECASE)

_WORDS = {
    Locale.ES: frozenset(
        {"de", "la", "que", "el", "los", "las", "cada", "una", "un", "por", "cuanto", "en", "se"}
    ),
    Locale.EN: frozenset(
        {"the", "of", "and", "each", "which", "what", "how", "is", "are", "you", "this", "with"}
    ),
}


def _count(text: str, locale: Locale) -> int:
    words = "".join(c if c.isalnum() else " " for c in normalize_text(text)).split()
    return sum(word in _WORDS[locale] for word in words)


def is_wrong_language(text: str, locale: Locale) -> bool:
    """Tell whether the text is clearly in the other language."""
    other = Locale.EN if locale is Locale.ES else Locale.ES
    return _count(text, other) > _count(text, locale)
