"""Upload and table endpoints."""

from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from dataguia.api.main import create_app
from dataguia.settings import Settings


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path, max_upload_mb=1)))


def _upload(client: TestClient, company: str, name: str, content: bytes) -> Response:
    return client.post(
        f"/companies/{company}/files", content=content, headers={"X-Filename": quote(name)}
    )


def test_upload_and_list(client: TestClient, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "varias_hojas.xlsx").read_bytes()
    response = _upload(client, "acme", "Año 2026.xlsx", content)
    assert response.status_code == 201
    assert response.json()["original_name"] == "Año 2026.xlsx"
    tables = client.get("/companies/acme/tables").json()
    assert [t["name"] for t in tables] == ["ano_2026_ventas", "ano_2026_inventario_2026"]


def test_preview(client: TestClient) -> None:
    table = _upload(client, "acme", "v.csv", b"A,B\nx,1\ny,\nz,3\n").json()["tables"][0]
    response = client.get(f"/companies/acme/tables/{table['id']}/preview", params={"limit": 2})
    assert response.json() == {"columns": ["a", "b"], "rows": [["x", "1"], ["y", None]]}


def test_preview_limit_is_bounded(client: TestClient) -> None:
    response = client.get("/companies/acme/tables/x/preview", params={"limit": 100_000})
    assert response.status_code == 422


def test_rejected_file_returns_a_translatable_code(client: TestClient) -> None:
    response = _upload(client, "acme", "v.exe", b"MZ")
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "unsupported_extension", "params": {}}}


def test_too_large_file(client: TestClient) -> None:
    response = _upload(client, "acme", "v.csv", b"a" * (1024 * 1024 + 1))
    assert response.status_code == 413
    assert response.json()["error"] == {"code": "too_large", "params": {"limit_mb": 1}}


def test_missing_filename(client: TestClient) -> None:
    assert client.post("/companies/acme/files", content=b"a,b\n1,2\n").status_code == 422


def test_invalid_company(client: TestClient) -> None:
    response = client.get("/companies/CON/tables")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_company"


def test_one_company_cannot_read_tables_of_another(client: TestClient) -> None:
    table = _upload(client, "uno", "v.csv", b"a,b\nx,1\n").json()["tables"][0]
    assert client.get("/companies/dos/tables").json() == []
    response = client.get(f"/companies/dos/tables/{table['id']}/preview")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert client.get("/companies/dos/audit").json() == []


def test_audit_endpoint(client: TestClient) -> None:
    _upload(client, "acme", "v.csv", b"a,b\nx,1\n")
    (entry,) = client.get("/companies/acme/audit").json()
    assert entry["action"] == "file_loaded"
    assert entry["user"] == "local"


def test_a_programming_error_is_not_reported_as_not_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(Settings(data_dir=tmp_path))

    def bug(_: str) -> None:
        raise KeyError("bug")

    monkeypatch.setattr(app.state.container.uploads, "list_tables", bug)
    response = TestClient(app, raise_server_exceptions=False).get("/companies/acme/tables")
    assert response.status_code == 500
