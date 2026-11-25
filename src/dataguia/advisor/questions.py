"""Remove the questions of the AI that the table can't answer.

A question about stock needs a stock column, whatever the model says. The topics live in
``dictionaries/question_topics.json``, so anyone can extend them.
"""

import re
from collections.abc import Collection, Sequence
from functools import lru_cache

from pydantic import BaseModel

from dataguia.profiling.concepts import load_dictionary
from dataguia.profiling.values import normalize_text

_WORD = re.compile(r"\w+")


class Topic(BaseModel):
    """Words that reveal a topic, and the columns that can answer it (any of them)."""

    words: list[str]
    concepts: list[str]
    """Empty when no table can answer it: advice and forecasts come in later phases."""
    exact: bool = False
    """Whether the whole word must match, and not only its beginning."""

    def is_in(self, words: Sequence[str]) -> bool:
        """Whether the question is about this topic."""
        if self.exact:
            return any(word in self.words for word in words)
        return any(word.startswith(start) for word in words for start in self.words)


@lru_cache
def _topics() -> tuple[Topic, ...]:
    entries = load_dictionary("question_topics.json").values()
    return tuple(Topic.model_validate(entry) for entry in entries)


def _is_answerable(question: str, concepts: Collection[str]) -> bool:
    words = _WORD.findall(normalize_text(question))
    return all(
        any(concept in concepts for concept in topic.concepts)
        for topic in _topics()
        if topic.is_in(words)
    )


def answerable_questions(questions: Sequence[str], concepts: Collection[str]) -> list[str]:
    """Keep the questions that a table with these kinds of columns can answer."""
    return [question for question in questions if _is_answerable(question, concepts)]
