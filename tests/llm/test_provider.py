"""The Ollama provider and the structured answers with retries."""

import json
from typing import Any

import httpx
import pytest
from pydantic import BaseModel, ValidationError

from dataguia.llm import (
    Completion,
    LLMConfig,
    LLMError,
    LLMErrorCode,
    Message,
    OllamaProvider,
    ProviderKind,
    ask_structured,
    create_provider,
)


class Answer(BaseModel):
    """A tiny answer for the tests."""

    text: str


def _ollama(handler: Any, **config: Any) -> OllamaProvider:
    settings = LLMConfig(provider=ProviderKind.OLLAMA, model="modelo", **config)
    return OllamaProvider(settings, transport=httpx.MockTransport(handler))


def _chat(content: str) -> httpx.Response:
    return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})


# ---------------------------------------------------------------- Ollama


def test_request_follows_the_ollama_protocol() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _chat("{}")

    _ollama(handler).complete([Message(role="user", content="hola")], Answer.model_json_schema())
    (request,) = seen
    body = json.loads(request.content)
    assert str(request.url) == "http://127.0.0.1:11434/api/chat"
    assert body["model"] == "modelo"
    assert body["stream"] is False
    assert body["format"] == Answer.model_json_schema()
    assert body["messages"] == [{"role": "user", "content": "hola"}]
    assert body["options"]["temperature"] == 0
    assert body["options"]["num_ctx"] >= 8192


def _raise(error: type[httpx.TransportError]) -> Any:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error("x", request=request)

    return handler


@pytest.mark.parametrize(
    ("handler", "code"),
    [
        (_raise(httpx.ConnectError), LLMErrorCode.UNREACHABLE),
        (_raise(httpx.ReadTimeout), LLMErrorCode.TIMEOUT),
        (lambda _: httpx.Response(404, json={"error": "no model"}), LLMErrorCode.MODEL_MISSING),
        (lambda _: httpx.Response(500), LLMErrorCode.UNREACHABLE),
        (lambda _: httpx.Response(200, text="x"), LLMErrorCode.INVALID_ANSWER),
        (lambda _: httpx.Response(200, json={"message": {}}), LLMErrorCode.INVALID_ANSWER),
        (lambda _: httpx.Response(200, json=[1]), LLMErrorCode.INVALID_ANSWER),
    ],
)
def test_failures_have_a_clear_code(handler: Any, code: LLMErrorCode) -> None:
    with pytest.raises(LLMError) as error:
        _ollama(handler).complete([Message(role="user", content="x")], {})
    assert error.value.code is code


@pytest.mark.parametrize(
    ("models", "code"),
    [
        (["modelo"], None),
        (["modelo:latest"], None),
        (["otro"], LLMErrorCode.MODEL_MISSING),
        ([], LLMErrorCode.MODEL_MISSING),
    ],
)
def test_check_tells_if_the_model_is_installed(
    models: list[str], code: LLMErrorCode | None
) -> None:
    provider = _ollama(
        lambda _: httpx.Response(200, json={"models": [{"name": name} for name in models]})
    )
    assert provider.check() is code


def test_check_when_ollama_is_off() -> None:
    assert _ollama(_raise(httpx.ConnectError)).check() is LLMErrorCode.UNREACHABLE


@pytest.mark.parametrize(
    "url", ["http://localhost:11434", "http://127.0.0.1:1", "http://[::1]:1", "http://ollama:11434"]
)
def test_local_addresses_are_accepted(url: str) -> None:
    assert LLMConfig(base_url=url)


@pytest.mark.parametrize(
    "url",
    [
        "http://evil.example",
        "http://localhost.evil.example",
        "http://localhost@evil.example",
        "http://10.0.0.5:11434",
        "file:///etc/passwd",
        "localhost:11434",
    ],
)
def test_local_means_local(url: str) -> None:
    """The promise is that nothing leaves this computer."""
    with pytest.raises(ValidationError):
        LLMConfig(base_url=url)


def test_a_remote_server_needs_an_explicit_choice() -> None:
    assert LLMConfig(base_url="http://10.0.0.5:11434", allow_remote=True)


def test_system_proxies_are_ignored() -> None:
    """A proxy would send the data out of this computer."""
    provider = OllamaProvider(LLMConfig(provider=ProviderKind.OLLAMA))
    assert provider._http.trust_env is False


def test_ai_is_off_by_default() -> None:
    assert create_provider(LLMConfig()) is None
    assert create_provider(LLMConfig(provider=ProviderKind.OLLAMA)) is not None


# ---------------------------------------------------------------- structured answers


class Scripted:
    """A provider that answers from a list and remembers what it was asked."""

    name = "scripted"
    model = "test"
    is_local = True

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.asked: list[list[Message]] = []

    def complete(self, messages: list[Message], schema: dict[str, Any]) -> Completion:
        self.asked.append(list(messages))
        return Completion(text=self.answers.pop(0), model=self.model)

    def check(self) -> LLMErrorCode | None:
        return None


def _ask(provider: Scripted, check: Any = lambda _: []) -> Any:
    messages = [Message(role="user", content="x")]
    return ask_structured(provider, messages, Answer, max_attempts=3, check=check)


def test_valid_answer() -> None:
    result = _ask(Scripted('{"text": "hola"}'))
    assert (result.value.text, result.attempts) == ("hola", 1)


@pytest.mark.parametrize("bad", ["no es json", "{}", '{"text": 5}', "", '```json\n{"text"'])
def test_invalid_answer_is_retried_with_the_reason(bad: str) -> None:
    provider = Scripted(bad, '{"text": "bien"}')
    result = _ask(provider)
    assert (result.value.text, result.attempts) == ("bien", 2)
    assert len(provider.asked[1]) == 3
    assert provider.asked[1][1].role == "assistant"


def test_answer_that_breaks_our_rules_is_retried() -> None:
    provider = Scripted('{"text": "malo"}', '{"text": "bueno"}')
    result = _ask(provider, lambda a: ["wrong word"] if a.text == "malo" else [])
    assert result.value.text == "bueno"
    assert "wrong word" in provider.asked[1][-1].content


def test_gives_up_after_the_maximum() -> None:
    provider = Scripted("x", "x", "x", '{"text": "tarde"}')
    with pytest.raises(LLMError) as error:
        _ask(provider)
    assert error.value.code is LLMErrorCode.INVALID_ANSWER
    assert len(provider.asked) == 3


@pytest.mark.parametrize("model", ["gpt-oss:120b-cloud", "glm:cloud", "X:CLOUD"])
def test_cloud_models_are_not_local_even_through_localhost(model: str) -> None:
    """Ollama sends these to outside servers, so they need an explicit choice."""
    with pytest.raises(ValidationError):
        LLMConfig(model=model)
    assert not LLMConfig(model=model, allow_remote=True).is_local


def test_a_local_model_can_have_cloud_in_its_name() -> None:
    assert LLMConfig(model="cloudy:7b").is_local
