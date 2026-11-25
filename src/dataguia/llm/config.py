"""Settings of the AI layer. Set with ``DATAGUIA_LLM__<NAME>``."""

from enum import StrEnum
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

# The privacy rule of the project. It is a ceiling, not a default.
MAX_SAMPLE_ROWS = 20

# Names that stay on this computer (or on its private Docker network).
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "ollama", "host.docker.internal"})


class ProviderKind(StrEnum):
    """Where the model runs."""

    NONE = "none"
    OLLAMA = "ollama"
    ANTHROPIC = "anthropic"


DEFAULT_MODELS = {
    ProviderKind.NONE: "qwen2.5:7b",
    ProviderKind.OLLAMA: "qwen2.5:7b",
    ProviderKind.ANTHROPIC: "claude-opus-5-5",
}


class LLMConfig(BaseModel):
    """Settings of the AI layer."""

    # A configuration error must not print the key.
    model_config = ConfigDict(hide_input_in_errors=True)

    provider: ProviderKind = ProviderKind.NONE
    model: str = ""
    """Empty means the default of the provider."""
    api_key: SecretStr | None = None
    """Only for external providers. It is never written to the log or the screen."""
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    """How much an external model thinks. More effort costs more."""
    max_calls_per_day: int = Field(default=50, ge=1)
    """Calls outside this computer, per company."""
    base_url: str = "http://127.0.0.1:11434"
    """Not "localhost": Windows tries IPv6 first and each call takes one more second."""
    allow_remote: bool = False
    """Must be turned on to send data to another computer."""
    timeout_seconds: float = Field(default=180, gt=0)
    max_attempts: int = Field(default=3, ge=1, le=5)
    context_tokens: int = Field(default=8192, ge=8192)
    max_sample_rows: int = Field(default=MAX_SAMPLE_ROWS, ge=0, le=MAX_SAMPLE_ROWS)
    max_prompt_chars: int = Field(default=14_000, ge=2_000)
    """Longer prompts don't fit in the context, and Ollama would cut them silently."""

    @model_validator(mode="after")
    def _local_means_local(self) -> "LLMConfig":
        self.model = self.model or DEFAULT_MODELS[self.provider]
        url = urlsplit(self.base_url)
        if url.scheme not in ("http", "https") or not url.hostname:
            raise ValueError("base_url must be an http(s) address")
        if not self.is_local and not self.allow_remote:
            raise ValueError("the model is not local; set allow_remote to accept it")
        return self

    @property
    def is_local(self) -> bool:
        """Whether the model runs on this computer."""
        if self.provider is ProviderKind.ANTHROPIC:
            return False
        # Ollama runs models tagged "cloud" on outside servers, even through localhost.
        is_cloud = self.model.lower().partition(":")[2].endswith("cloud")
        return not is_cloud and urlsplit(self.base_url).hostname in LOCAL_HOSTS
