"""What a column should be, judging by its name in Spanish or English.

The words live in ``dictionaries/concepts.json``, so anyone can extend them.
"""

import json
from functools import lru_cache
from importlib import resources

from pydantic import BaseModel

from dataguia.profiling.types import ValueType


class Concept(BaseModel):
    """A business idea a column can hold, such as a price or a customer."""

    name: str
    type: ValueType
    words: list[str]


def load_dictionary(filename: str) -> dict[str, dict[str, object]]:
    """Read one of the packaged JSON dictionaries."""
    path = resources.files("dataguia.dictionaries").joinpath(filename)
    data: dict[str, dict[str, object]] = json.loads(path.read_text(encoding="utf-8"))
    return data


@lru_cache
def _phrases() -> dict[tuple[str, ...], Concept]:
    phrases: dict[tuple[str, ...], Concept] = {}
    for name, entry in load_dictionary("concepts.json").items():
        concept = Concept.model_validate({"name": name, **entry})
        for word in concept.words:
            phrases[tuple(word.split("_"))] = concept
    return phrases


def _singular(token: str) -> str:
    return token[:-1] if len(token) > 3 and token.endswith("s") else token


def find_concept(technical_name: str) -> Concept | None:
    """Match the longest known phrase in the name; the first one wins a tie."""
    tokens = technical_name.split("_")
    phrases = _phrases()
    for size in range(len(tokens), 0, -1):
        for start in range(len(tokens) - size + 1):
            part = tuple(tokens[start : start + size])
            found = phrases.get(part) or phrases.get(tuple(map(_singular, part)))
            if found:
                return found
    return None


def concept_named(name: str) -> Concept:
    """A concept by its name, such as ``"invoice"``."""
    return next(c for c in _phrases().values() if c.name == name)
