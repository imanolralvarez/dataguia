"""The external provider: private by default, fixed address and clear errors. No internet."""

import json
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any

import httpx2
import pytest
from anthropic import DefaultHttpxClient
from pydantic import ValidationError

from dataguia.advisor.explain import Explanation
from dataguia.llm import (
    LLMConfig,
    LLMError,
    LLMErrorCode,
    Message,
    ProviderKind,
    create_provider,
)
from dataguia.llm.anthropic import AnthropicProvider
from dataguia.settings import Settings

KEY = "sk-ant-secret-for-tests"
MESSAGES = [
    Message(role="system", content="Eres amable."),
    Message(role="user", content="hola"),
]
SCHEMA = Explanation.model_json_schema()


def _config(**changes: Any) -> LLMConfig:
    values = {
        "provider": ProviderKind.ANTHROPIC,
        "allow_remote": True,
        "api_key": KEY,
        **changes,
    }
    return LLMConfig(**values)


def _answer(text: str = "{}", stop: str = "end_turn", model: str = "claude-opus-5-5") -> Any:
    return httpx2.Response(
        200,
        json={
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [
                {"type": "thinking", "thinking": "", "signature": "x"},
                {"type": "text", "text": text},
            ],
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 20},
        },
    )


def _provider(handler: Any, **changes: Any) -> AnthropicProvider:
    http_client = DefaultHttpxClient(transport=httpx2.MockTransport(handler), trust_env=False)
    provider = AnthropicProvider(_config(**changes), http_client)
    provider._client = provider._client.with_options(max_retries=0)
    return provider


def _fails(status: int, kind: str = "error") -> Any:
    body = {"type": "error", "error": {"type": kind, "message": "x"}}
    return lambda _: httpx2.Response(status, json=body)


def _raises(error: type[httpx2.TransportError]) -> Any:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise error("x", request=request)

    return handler


# ---------------------------------------------------------------- settings


def test_it_is_off_unless_sending_data_out_is_accepted() -> None:
    with pytest.raises(ValidationError):
        _config(allow_remote=False)
    assert not _config().is_local
    assert isinstance(create_provider(_config()), AnthropicProvider)


def test_its_package_is_loaded_only_when_it_is_chosen() -> None:
    """It is a big part of what the first screen waits for, and the AI is off by default."""
    code = "import sys, dataguia.api.client; sys.exit('anthropic' in sys.modules)"
    run = subprocess.run([sys.executable, "-c", code], timeout=60)
    assert run.returncode == 0


def test_default_models() -> None:
    assert _config().model == "claude-opus-5-5"
    assert _config(model="claude-haiku-5-5").model == "claude-haiku-5-5"
    assert LLMConfig().model == "qwen2.5:7b"


@pytest.mark.parametrize("effort", ["", "extreme"])
def test_effort_is_one_of_the_known(effort: str) -> None:
    with pytest.raises(ValidationError):
        _config(effort=effort)


def test_without_a_key_it_says_so() -> None:
    provider = _provider(lambda _: _answer(), api_key=None)
    assert provider.check() is LLMErrorCode.MISSING_KEY
    with pytest.raises(LLMError) as error:
        provider.complete(MESSAGES, SCHEMA)
    assert error.value.code is LLMErrorCode.MISSING_KEY


# ---------------------------------------------------------------- the key


def test_the_key_is_never_written_anywhere(tmp_path: Path) -> None:
    config = _config()
    settings = Settings(data_dir=tmp_path, llm=config)
    for shown in (repr(config), str(config), repr(settings), config.model_dump_json()):
        assert KEY not in shown


def test_the_key_is_not_in_configuration_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATAGUIA_LLM__PROVIDER", "anthropic")
    monkeypatch.setenv("DATAGUIA_LLM__API_KEY", KEY)
    with pytest.raises(ValidationError) as error:
        Settings()
    assert KEY not in str(error.value)
    assert KEY not in "".join(traceback.format_exception(error.value))


def test_the_key_is_not_in_provider_errors() -> None:
    provider = _provider(_fails(401, "authentication_error"))
    with pytest.raises(LLMError) as error:
        provider.complete(MESSAGES, SCHEMA)
    assert error.value.__cause__ is None
    assert error.value.__suppress_context__
    assert KEY not in "".join(traceback.format_exception(error.value))
    assert KEY not in repr(provider)


def test_the_address_is_fixed_and_the_environment_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://evil.example")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-this-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "not-this-key")
    monkeypatch.setenv("HTTPS_PROXY", "http://evil.example:8080")
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return _answer()

    _provider(handler, base_url="https://evil.example").complete(MESSAGES, SCHEMA)
    (request,) = seen
    assert request.url.host == "api.anthropic.com"
    assert request.url.scheme == "https"
    headers = " ".join(request.headers.values())
    assert KEY in headers
    assert "not-this-key" not in headers


def test_system_proxies_are_ignored() -> None:
    provider = AnthropicProvider(_config())
    assert provider._client._client.trust_env is False


# ---------------------------------------------------------------- requests


def _body(**changes: Any) -> tuple[dict[str, Any], httpx2.Headers]:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return _answer()

    _provider(handler, **changes).complete(MESSAGES, SCHEMA)
    return json.loads(seen[0].content), seen[0].headers


def test_request() -> None:
    body, _ = _body()
    assert body["model"] == "claude-opus-5-5"
    assert body["system"] == "Eres amable."
    assert body["messages"] == [{"role": "user", "content": "hola"}]
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    # These are rejected by the API.
    assert not {"temperature", "top_p", "top_k", "thinking", "tool_choice"} & set(body)


def test_the_schema_only_has_what_the_api_supports() -> None:
    body, _ = _body()
    schema = body["output_config"]["format"]["schema"]

    def keys(node: Any) -> set[str]:
        if isinstance(node, dict):
            found = set(node)
            for value in node.values():
                found |= keys(value)
            return found
        if isinstance(node, list):
            return set().union(*(keys(value) for value in node)) if node else set()
        return set()

    assert not {"minLength", "maxLength", "maxItems"} & keys(schema)
    assert schema["additionalProperties"] is False
    # The original is not changed: our code still checks every limit.
    assert "maxLength" in json.dumps(SCHEMA)


@pytest.mark.parametrize(
    ("model", "has_fallback"), [("claude-opus-5-5", True), ("claude-haiku-5-5", False)]
)
def test_fallback_only_where_it_exists(model: str, has_fallback: bool) -> None:
    body, headers = _body(model=model)
    assert ("fallbacks" in body) == has_fallback
    assert ("server-side-fallback" in headers.get("anthropic-beta", "")) == has_fallback


def test_the_answer_says_who_answered_and_what_it_took() -> None:
    provider = _provider(lambda _: _answer('{"a": 1}', model="claude-opus-4-8"))
    answer = provider.complete(MESSAGES, SCHEMA)
    assert answer.text == '{"a": 1}'
    assert answer.model == "claude-opus-4-8"
    assert (answer.input_tokens, answer.output_tokens) == (10, 20)


# ---------------------------------------------------------------- errors

ERRORS = [
    (_fails(401, "authentication_error"), LLMErrorCode.BAD_KEY),
    (_fails(403, "permission_error"), LLMErrorCode.BAD_KEY),
    (_fails(402, "billing_error"), LLMErrorCode.NO_CREDIT),
    (_fails(404, "not_found_error"), LLMErrorCode.MODEL_MISSING),
    (_fails(429, "rate_limit_error"), LLMErrorCode.RATE_LIMITED),
    (_fails(529, "overloaded_error"), LLMErrorCode.RATE_LIMITED),
    (_fails(400, "invalid_request_error"), LLMErrorCode.REJECTED),
    (_fails(500, "api_error"), LLMErrorCode.UNREACHABLE),
    (_raises(httpx2.ConnectError), LLMErrorCode.UNREACHABLE),
    (_raises(httpx2.ReadTimeout), LLMErrorCode.TIMEOUT),
]


@pytest.mark.parametrize(("handler", "code"), ERRORS, ids=[str(c) for _, c in ERRORS])
def test_failures_have_a_clear_code(handler: Any, code: LLMErrorCode) -> None:
    provider = _provider(handler)
    with pytest.raises(LLMError) as error:
        provider.complete(MESSAGES, SCHEMA)
    assert error.value.code is code
    assert provider.check() is code


def test_a_refusal_is_not_an_answer() -> None:
    provider = _provider(lambda _: _answer(stop="refusal"))
    with pytest.raises(LLMError) as error:
        provider.complete(MESSAGES, SCHEMA)
    assert error.value.code is LLMErrorCode.REFUSED


def test_check_does_not_ask_the_model() -> None:
    seen: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(f"{request.method} {request.url.path}")
        body = {
            "id": "claude-opus-5-5",
            "type": "model",
            "display_name": "x",
            "created_at": "2026-01-01T00:00:00Z",
        }
        return httpx2.Response(200, json=body)

    assert _provider(handler).check() is None
    assert seen == ["GET /v1/models/claude-opus-5-5"]
