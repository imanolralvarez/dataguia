"""AI endpoints, with a fake Ollama server behind the real provider."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.llm import LLMConfig, OllamaProvider, ProviderKind
from dataguia.settings import Settings

ANSWER = {
    "summary": "Cada fila es una venta de un producto.",
    "columns": [{"name": "sku", "meaning": "El código de cada producto."}],
    "questions": ["¿Qué producto se vende más?"],
    "recommendations": [],
}
CSV = b"Fecha,SKU,Total\n15/03/2026,A01,5\n16/03/2026,A02,6\n"


def _client(tmp_path: Path, handler: Any = None) -> TestClient:
    settings = Settings(data_dir=tmp_path)
    if handler is None:
        return TestClient(create_app(settings))
    config = LLMConfig(provider=ProviderKind.OLLAMA, model="modelo", max_attempts=2)
    provider = OllamaProvider(config, transport=httpx.MockTransport(handler))
    return TestClient(create_app(settings, llm=provider))


def _fake_ollama(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "modelo:latest"}]})
    return httpx.Response(200, json={"message": {"content": json.dumps(ANSWER)}})


def _off(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("off", request=request)


def _explain(client: TestClient, company: str = "acme") -> httpx.Response:
    headers = {"X-Filename": "ventas.csv"}
    response = client.post("/companies/acme/files", content=CSV, headers=headers)
    table = response.json()["tables"][0]["id"]
    return client.post(
        f"/companies/{company}/tables/{table}/explanation",
        json={"language": "es", "mask_sensitive": True},
    )


def test_explanation(tmp_path: Path) -> None:
    response = _explain(_client(tmp_path, _fake_ollama))
    assert response.status_code == 200
    assert response.json() == ANSWER


def test_status(tmp_path: Path) -> None:
    status = _client(tmp_path, _fake_ollama).get("/ai").json()
    assert status == {
        "enabled": True,
        "ready": True,
        "model": "modelo",
        "problem": None,
        "local": True,
        "provider": "ollama",
        "agent": True,
    }


def test_status_when_ollama_is_off(tmp_path: Path) -> None:
    status = _client(tmp_path, _off).get("/ai").json()
    assert (status["enabled"], status["ready"], status["problem"]) == (True, False, "unreachable")


def test_status_without_ai(tmp_path: Path) -> None:
    status = _client(tmp_path).get("/ai").json()
    assert (status["enabled"], status["problem"]) == (False, "disabled")


@pytest.mark.parametrize(
    ("handler", "code"),
    [
        (None, "ai_disabled"),
        (_off, "ai_unreachable"),
        (lambda _: httpx.Response(404), "ai_model_missing"),
        (
            lambda _: httpx.Response(200, json={"message": {"content": "no"}}),
            "ai_invalid_answer",
        ),
    ],
)
def test_failures_are_translatable(tmp_path: Path, handler: Any, code: str) -> None:
    response = _explain(_client(tmp_path, handler))
    assert response.status_code == 503
    assert response.json() == {"error": {"code": code, "params": {}}}


def test_the_rest_works_when_the_ai_is_off(tmp_path: Path) -> None:
    client = _client(tmp_path, _off)
    _explain(client)
    (table,) = client.get("/companies/acme/tables").json()
    assert client.get(f"/companies/acme/tables/{table['id']}/diagnosis").status_code == 200
    assert client.get("/companies/acme/advice").json()["kinds"] == ["sales"]


def test_another_company_gets_not_found(tmp_path: Path) -> None:
    assert _explain(_client(tmp_path, _fake_ollama), company="otra").status_code == 404


def test_masking_is_on_by_default(tmp_path: Path) -> None:
    sent: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.content.decode())
        return _fake_ollama(request)

    client = _client(tmp_path, handler)
    csv = b"Fecha,Correo,Total\n15/03/2026,ana@example.com,5\n"
    headers = {"X-Filename": "v.csv"}
    table = client.post("/companies/acme/files", content=csv, headers=headers).json()["tables"][0]
    url = f"/companies/acme/tables/{table['id']}/explanation"
    client.post(url, json={"language": "es"})
    assert sent
    assert "ana@example.com" not in "".join(sent)


def test_a_remote_server_is_never_called_local(tmp_path: Path) -> None:
    config = LLMConfig(
        provider=ProviderKind.OLLAMA, base_url="http://10.0.0.5:11434", allow_remote=True
    )
    provider = OllamaProvider(config, transport=httpx.MockTransport(_fake_ollama))
    client = TestClient(create_app(Settings(data_dir=tmp_path), llm=provider))
    assert client.get("/ai").json()["local"] is False
