"""Tests for the /health endpoint and the client the UI uses to call it."""

import httpx
from fastapi.testclient import TestClient

from dataguia import __version__
from dataguia.api.client import ApiClient
from dataguia.api.main import create_app


def test_health_returns_ok_and_version() -> None:
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_unknown_route_returns_404() -> None:
    client = TestClient(create_app())
    assert client.get("/does-not-exist").status_code == 404


def _client_with(handler: httpx.MockTransport) -> ApiClient:
    return ApiClient("http://api.test", transport=handler)


def test_client_parses_healthy_response() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"status": "ok", "version": "9.9.9"})
    )
    health = _client_with(transport).health()
    assert health is not None
    assert health.version == "9.9.9"


def test_client_returns_none_when_server_is_down() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    assert _client_with(httpx.MockTransport(refuse)).health() is None


def test_client_returns_none_on_server_error() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    assert _client_with(transport).health() is None


def test_client_returns_none_on_unexpected_body() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"foo": 1}))
    assert _client_with(transport).health() is None


def test_every_answer_carries_the_security_headers() -> None:
    client = TestClient(create_app())
    headers = client.get("/health").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Cache-Control"] == "no-store"
    assert headers["Content-Security-Policy"].startswith("default-src 'none'")
    # Errors too, and the documentation keeps working (it loads scripts from a CDN).
    assert client.get("/does-not-exist").headers["X-Frame-Options"] == "DENY"
    assert "Content-Security-Policy" not in client.get("/docs").headers
