"""Answers with a fixed shape: validated, and asked again when they are wrong."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from dataguia.llm.provider import LLMError, LLMErrorCode, LLMProvider, Message

MAX_REASON_CHARS = 800


@dataclass(frozen=True)
class StructuredAnswer[T]:
    """A valid answer and how many attempts it took."""

    value: T
    attempts: int


def _problems[T: BaseModel](
    text: str, kind: type[T], check: Callable[[T], list[str]]
) -> tuple[T | None, list[str]]:
    try:
        value = kind.model_validate_json(text)
    except ValidationError as exc:
        # Only where and what, not the input, so the answer isn't repeated in the prompt.
        return None, [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
    return value, check(value)


def ask_structured[T: BaseModel](
    provider: LLMProvider,
    messages: list[Message],
    kind: type[T],
    max_attempts: int,
    check: Callable[[T], list[str]],
    schema: dict[str, Any] | None = None,
) -> StructuredAnswer[T]:
    """Ask until the answer is valid, telling the model what was wrong.

    ``schema`` can be stricter than the one of ``kind``, for rules known only at run time.
    """
    conversation = list(messages)
    for attempt in range(1, max_attempts + 1):
        text = provider.complete(conversation, schema or kind.model_json_schema()).text
        value, problems = _problems(text, kind, check)
        if value is not None and not problems:
            return StructuredAnswer(value, attempt)
        reason = "; ".join(problems)[:MAX_REASON_CHARS]
        conversation = [
            *messages,
            Message(role="assistant", content=text),
            Message(
                role="user",
                content=f"That answer is not valid: {reason}. Answer again, only with the JSON.",
            ),
        ]
    raise LLMError(LLMErrorCode.INVALID_ANSWER)
