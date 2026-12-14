"""With a login, the API answers nothing without a session, except health and the demo."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from dataguia.api.main import create_app
from dataguia.auth import hash_password
from dataguia.settings import AuthConfig, DemoConfig, Settings
from dataguia.storage.demo import new_company

PASSWORD = "una-clave-larga-de-prueba"
AUTH = AuthConfig(username="imanol", password_hash=SecretStr(hash_password(PASSWORD, n=2**10, p=1)))
PROFILE = {"name": "Minisúper Sol", "color": "#4263EB"}


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path, auth=AUTH)))


def _login(client: TestClient) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": "imanol", "password": PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/companies/sol/tables"),
        ("PUT", "/companies/sol/profile"),
        ("GET", "/companies/sol/backup.zip"),
        ("GET", "/operator/companies"),
        ("GET", "/ai"),
        ("POST", "/auth/logout"),
    ],
)
def test_without_a_session_everything_is_refused(
    client: TestClient, method: str, path: str
) -> None:
    # Bytes, as they arrive over the wire: an accent must give 401, never a 500.
    tokens = (b"Bearer inventado", b"Basic x", "Bearer é".encode(), b"Bearer ")
    for headers in ({}, *({"Authorization": token} for token in tokens)):
        response = client.request(method, path, json=PROFILE, headers=headers)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"
        # The refusal carries the same protective headers as any answer.
        assert response.headers["X-Frame-Options"] == "DENY"


def test_health_and_the_login_itself_stay_open(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/auth").json() == {"required": True}


def test_the_audit_log_names_the_real_user(client: TestClient) -> None:
    headers = _login(client)
    assert client.put("/companies/sol/profile", json=PROFILE, headers=headers).status_code == 204
    entries = client.get("/companies/sol/audit", headers=headers).json()
    assert {entry["user"] for entry in entries} == {"imanol"}


def test_wrong_password_and_then_the_lock(client: TestClient) -> None:
    wrong = {"username": "imanol", "password": "no-es-la-clave"}
    for _ in range(AUTH.max_failures):
        response = client.post("/auth/login", json=wrong)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "login_failed"
    response = client.post("/auth/login", json={"username": "imanol", "password": PASSWORD})
    assert response.status_code == 429
    assert response.json()["error"] == {"code": "login_locked", "params": {"minutes": 15}}


def test_logout_closes_the_session(client: TestClient) -> None:
    headers = _login(client)
    assert client.post("/auth/logout", headers=headers).status_code == 204
    assert client.get("/companies/sol/tables", headers=headers).status_code == 401


def test_without_a_hash_nothing_changes(tmp_path: Path) -> None:
    client = TestClient(create_app(Settings(data_dir=tmp_path)))
    assert client.get("/auth").json() == {"required": False}
    assert client.post("/auth/login", json={"username": "a", "password": "b"}).status_code == 404
    client.put("/companies/sol/profile", json=PROFILE)
    assert [entry["user"] for entry in client.get("/companies/sol/audit").json()] == ["local"]


def test_the_public_demo_never_asks(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, auth=AUTH, demo=DemoConfig(enabled=True))
    client = TestClient(create_app(settings))
    assert client.get("/auth").json() == {"required": False}
    assert client.get(f"/companies/{new_company()}/tables").status_code == 200
