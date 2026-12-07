"""Tests for the /health endpoint and the client the UI uses to call it."""

import logging
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from dataguia import __version__
from dataguia.api.client import ApiClient
from dataguia.api.main import create_app
from dataguia.settings import Settings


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


def test_each_request_leaves_one_log_line_without_the_query(
    caplog: pytest.LogCaptureFixture,
) -> None:
    client = TestClient(create_app())
    with caplog.at_level(logging.INFO, logger="dataguia"):
        client.get("/health?secret=1")
    lines = [r.getMessage() for r in caplog.records if r.name == "dataguia.api.main"]
    assert len(lines) == 1
    assert lines[0].startswith("GET /health 200 ")
    assert "secret" not in lines[0]


def test_health_says_unavailable_when_the_metadata_database_fails(tmp_path: Path) -> None:
    """A health check must prove the database answers, not only that Python runs."""
    app = create_app(Settings(data_dir=tmp_path))

    def broken() -> None:
        raise OperationalError("SELECT 1", {}, Exception("down"))

    app.state.container.__dict__["sessions"] = broken
    response = TestClient(app).get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"
    assert "down" not in response.text
