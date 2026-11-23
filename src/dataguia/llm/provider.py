"""Common interface of every AI provider."""

from enum import StrEnum
from typing import Any, Literal, Protocol

from pydantic import BaseModel


class LLMErrorCode(StrEnum):
    """Why the AI couldn't answer. The UI translates ``errors.ai_<code>``."""

    DISABLED = "disabled"
    UNREACHABLE = "unreachable"
    MODEL_MISSING = "model_missing"
    TIMEOUT = "timeout"
    INVALID_ANSWER = "invalid_answer"


class LLMError(Exception):
    """The AI couldn't answer. The rest of the app keeps working."""

    def __init__(self, code: LLMErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


class Message(BaseModel):
    """One message of the conversation."""

    role: Literal["system", "user", "assistant"]
    content: str


class LLMProvider(Protocol):
    """What the app needs from an AI model."""

    name: str
    model: str
    is_local: bool
    """Whether the data stays on this computer."""

    def complete(self, messages: list[Message], schema: dict[str, Any]) -> str:
        """Answer with JSON text that follows the schema. Raises ``LLMError``."""
        ...

    def check(self) -> LLMErrorCode | None:
        """Return why it isn't ready, or ``None`` if it is."""
        ...
