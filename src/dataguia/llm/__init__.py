"""AI layer: interchangeable providers, private context and validated answers."""

from dataguia.llm.config import MAX_SAMPLE_ROWS, LLMConfig, ProviderKind
from dataguia.llm.context import TablePayload, build_payload, safe_name
from dataguia.llm.ollama import OllamaProvider
from dataguia.llm.provider import Completion, LLMError, LLMErrorCode, LLMProvider, Message
from dataguia.llm.structured import StructuredAnswer, ask_structured


def create_provider(config: LLMConfig) -> LLMProvider | None:
    """Build the configured provider, or ``None`` when AI is off."""
    match config.provider:
        case ProviderKind.ANTHROPIC:
            # Only here: its package is big, and every screen would wait for it.
            from dataguia.llm.anthropic import AnthropicProvider

            return AnthropicProvider(config)
        case ProviderKind.OLLAMA:
            return OllamaProvider(config)
        case ProviderKind.NONE:
            return None


__all__ = [
    "MAX_SAMPLE_ROWS",
    "Completion",
    "LLMConfig",
    "LLMError",
    "LLMErrorCode",
    "LLMProvider",
    "Message",
    "OllamaProvider",
    "ProviderKind",
    "StructuredAnswer",
    "TablePayload",
    "ask_structured",
    "build_payload",
    "create_provider",
    "safe_name",
]
