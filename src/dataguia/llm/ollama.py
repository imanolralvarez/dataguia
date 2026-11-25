"""Local models with Ollama: nothing leaves this computer."""

from typing import Any

import httpx

from dataguia.llm.config import LLMConfig
from dataguia.llm.provider import Completion, LLMError, LLMErrorCode, Message

CHECK_TIMEOUT_SECONDS = 3.0


class OllamaProvider:
    """Talks to the Ollama HTTP API."""

    name = "ollama"

    def __init__(self, config: LLMConfig, transport: httpx.BaseTransport | None = None) -> None:
        self.model = config.model
        self.is_local = config.is_local
        self._config = config
        # trust_env=False ignores system proxies, which would send the data outside.
        # Redirects are not followed for the same reason (it's the httpx default).
        self._http = httpx.Client(
            base_url=config.base_url,
            timeout=config.timeout_seconds,
            transport=transport,
            trust_env=False,
        )

    def complete(self, messages: list[Message], schema: dict[str, Any]) -> Completion:
        """Ask the model. Ollama forces the answer to follow the JSON schema."""
        body = {
            "model": self.model,
            "messages": [message.model_dump() for message in messages],
            "stream": False,
            "format": schema,
            # Temperature 0: same question, same answer.
            "options": {"temperature": 0, "num_ctx": self._config.context_tokens},
        }
        try:
            response = self._http.post("/api/chat", json=body)
        except httpx.TimeoutException as exc:
            raise LLMError(LLMErrorCode.TIMEOUT) from exc
        except httpx.HTTPError as exc:
            raise LLMError(LLMErrorCode.UNREACHABLE) from exc
        if response.status_code == httpx.codes.NOT_FOUND:
            raise LLMError(LLMErrorCode.MODEL_MISSING)
        if not response.is_success:
            raise LLMError(LLMErrorCode.UNREACHABLE)
        try:
            data = response.json()
            content = data["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMError(LLMErrorCode.INVALID_ANSWER) from exc
        return Completion(
            text=str(content),
            model=self.model,
            input_tokens=data.get("prompt_eval_count") or 0,
            output_tokens=data.get("eval_count") or 0,
        )

    def check(self) -> LLMErrorCode | None:
        """Tell whether Ollama is on and has the model."""
        try:
            response = self._http.get("/api/tags", timeout=CHECK_TIMEOUT_SECONDS)
            response.raise_for_status()
            installed = {str(model["name"]) for model in response.json()["models"]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return LLMErrorCode.UNREACHABLE
        if self.model in installed or f"{self.model}:latest" in installed:
            return None
        return LLMErrorCode.MODEL_MISSING
