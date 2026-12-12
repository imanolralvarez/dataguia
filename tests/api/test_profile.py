"""Routes of the client's profile."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path)))


def test_profile_round_trip(client: TestClient) -> None:
    assert client.get("/companies/acme/profile").json() is None
    body = {"name": "Ferretería El Tornillo", "color": "#2F9E44"}
    assert client.put("/companies/acme/profile", json=body).status_code == 204
    assert client.get("/companies/acme/profile").json() == body


def test_a_color_outside_the_list_is_refused(client: TestClient) -> None:
    body = {"name": "Acme", "color": "red"}
    assert client.put("/companies/acme/profile", json=body).status_code == 422
