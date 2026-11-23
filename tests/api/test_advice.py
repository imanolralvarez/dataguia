"""The advisor endpoint."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings

SALES = b"Fecha,SKU,Cantidad,Total\n15/03/2026,A01,1,5\n16/03/2026,A02,2,6\n17/03/2026,A01,1,5\n"
STOCK = b"Cod_Art,Existencias\nA01,10\nA02,20\n"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path)))


def _upload(client: TestClient, company: str, name: str, content: bytes) -> None:
    headers = {"X-Filename": name}
    client.post(f"/companies/{company}/files", content=content, headers=headers)


def test_advice_connects_tables_and_recommends(client: TestClient) -> None:
    _upload(client, "acme", "ventas.csv", SALES)
    _upload(client, "acme", "inventario.csv", STOCK)
    advice = client.get("/companies/acme/advice").json()
    assert advice["kinds"] == ["sales", "inventory"]
    (relation,) = advice["relations"]
    assert (relation["left_column"], relation["right_column"]) == ("sku", "cod_art")
    assert "customers" in [r["kind"] for r in advice["recommendations"]]


def test_advice_without_tables(client: TestClient) -> None:
    advice = client.get("/companies/acme/advice").json()
    assert advice == {"kinds": [], "relations": [], "recommendations": []}


def test_tables_of_another_company_are_never_used(client: TestClient) -> None:
    _upload(client, "acme", "ventas.csv", SALES)
    _upload(client, "otra", "inventario.csv", STOCK)
    assert client.get("/companies/acme/advice").json()["relations"] == []
    assert client.get("/companies/otra/advice").json()["kinds"] == ["inventory"]
