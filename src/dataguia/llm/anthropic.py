"""Claude through Anthropic's API. Data leaves this computer, so it is off by default."""

from typing import Any

import anthropic
from anthropic import DefaultHttpxClient, omit
from anthropic.types.beta import BetaMessageParam

from dataguia.llm.config import LLMConfig
from dataguia.llm.provider import Completion, LLMError, LLMErrorCode, Message

# Fixed on purpose: no setting or environment variable can send the key somewhere else.
API_URL = "https://api.anthropic.com"
MAX_TOKENS = 16_000
CHECK_TIMEOUT_SECONDS = 5.0
# If the model declines, the API itself asks another Anthropic model. Not every model has it.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
_WITH_FALLBACK = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")


def _error_code(error: anthropic.AnthropicError) -> LLMErrorCode:
    """What went wrong, most specific first."""
    match error:
        case anthropic.AuthenticationError() | anthropic.PermissionDeniedError():
            return LLMErrorCode.BAD_KEY
        case anthropic.NotFoundError():
            return LLMErrorCode.MODEL_MISSING
        case anthropic.RateLimitError() | anthropic.OverloadedError():
            return LLMErrorCode.RATE_LIMITED
        case anthropic.PaymentRequiredError():
            return LLMErrorCode.NO_CREDIT
        case anthropic.APITimeoutError():
            return LLMErrorCode.TIMEOUT
        case anthropic.BadRequestError():
            return LLMErrorCode.REJECTED
    return LLMErrorCode.UNREACHABLE


class AnthropicProvider:
    """Talks to Claude with the official package."""

    name = "anthropic"
    is_local = False

    def __init__(self, config: LLMConfig, http_client: DefaultHttpxClient | None = None) -> None:
        self.model = config.model
        self._effort = config.effort
        self._key = config.api_key.get_secret_value() if config.api_key else ""
        self._client = anthropic.Anthropic(
            # Never empty: the package would look for other credentials on this computer.
            api_key=self._key or "missing",
            base_url=API_URL,
            timeout=config.timeout_seconds,
            # trust_env=False ignores system proxies.
            http_client=http_client or DefaultHttpxClient(trust_env=False),
        )

    def complete(self, messages: list[Message], schema: dict[str, Any]) -> Completion:
        """Ask the model. The API forces the answer to follow the JSON schema."""
        if not self._key:
            raise LLMError(LLMErrorCode.MISSING_KEY)
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        conversation: list[BetaMessageParam] = [
            {"role": "assistant", "content": m.content}
            if m.role == "assistant"
            else {"role": "user", "content": m.content}
            for m in messages
            if m.role != "system"
        ]
        has_fallback = self.model.startswith(_WITH_FALLBACK)
        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system or omit,
                messages=conversation,
                output_config={
                    "effort": self._effort,
                    # It removes what the API doesn't support; our code still checks it.
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)},
                },
                betas=[FALLBACK_BETA] if has_fallback else omit,
                fallbacks="default" if has_fallback else omit,
            )
        except anthropic.AnthropicError as exc:
            # Without the original error, so nothing about the request can be shown.
            raise LLMError(_error_code(exc)) from None
        if response.stop_reason == "refusal":
            raise LLMError(LLMErrorCode.REFUSED)
        text = "".join(block.text for block in response.content if block.type == "text")
        return Completion(
            text=text,
            model=str(response.model),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )

    def check(self) -> LLMErrorCode | None:
        """Tell whether the key and the model are valid. This call is free."""
        if not self._key:
            return LLMErrorCode.MISSING_KEY
        client = self._client.with_options(timeout=CHECK_TIMEOUT_SECONDS, max_retries=0)
        try:
            client.models.retrieve(self.model)
        except anthropic.AnthropicError as exc:
            return _error_code(exc)
        return None
