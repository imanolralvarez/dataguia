"""Fixed glossary, so the AI always translates the same term the same way."""

from functools import lru_cache

from pydantic import BaseModel

from dataguia.profiling.concepts import load_dictionary
from dataguia.settings import Locale


class Term(BaseModel):
    """A term in both languages."""

    key: str
    es: str
    en: str

    def text(self, locale: Locale) -> str:
        """The term in a language."""
        return self.es if locale is Locale.ES else self.en


@lru_cache
def load_glossary() -> tuple[Term, ...]:
    """Read the packaged glossary."""
    entries = load_dictionary("glossary.json")
    return tuple(Term.model_validate({"key": key, **entry}) for key, entry in entries.items())
