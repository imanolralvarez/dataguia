"""Review and apply endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings

SALES = b"Fecha,SKU,Cantidad,Total\n15/03/2026,A1,1,5.00\n16/03/2026,A2,2,6.50\n"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path)))


def test_review_and_apply(client: TestClient) -> None:
    client.post("/companies/acme/files", content=SALES, headers={"X-Filename": "ventas.csv"})
    review = client.get("/companies/acme/review").json()
    ((table,), applied) = review["tables"], review["applied"]
    assert (table["table_name"], applied) == ("ventas", False)
    base = f"/companies/acme/tables/{table['table_id']}/findings"
    for card in table["cards"]:
        client.put(f"{base}/{card['finding']['id']}/decision", json={"action": "accept"})
    token = client.get("/companies/acme/review").json()["token"]
    (change,) = client.get("/companies/acme/review/changes").json()
    assert (change["table_name"], change["emptied_cells"]) == ("ventas", 0)
    old = client.post("/companies/acme/apply", json={"token": review["token"]})
    assert (old.status_code, old.json()["error"]["code"]) == (409, "review_changed")
    result = client.post("/companies/acme/apply", json={"token": token}).json()
    assert [t["table_name"] for t in result["tables"]] == ["ventas"]
    metrics = {m["id"]: m["value"] for m in result["model"]["current"]["metrics"]}
    assert metrics["net_sales"] == 11.5
    assert client.get("/companies/acme/review").json()["applied"]
    assert client.get("/companies/acme/apply").json() == {"can_undo": True}
    assert client.get("/companies/otra/apply").json() == {"can_undo": False}
    assert client.delete("/companies/otra/apply").status_code == 409
    assert client.delete("/companies/acme/apply").status_code == 204
    assert client.get("/companies/acme/model").json()["current"] is None


def test_other_company_sees_nothing(client: TestClient) -> None:
    client.post("/companies/acme/files", content=SALES, headers={"X-Filename": "ventas.csv"})
    assert client.get("/companies/otra/review").json()["tables"] == []


def test_invalid_company(client: TestClient) -> None:
    assert client.get("/companies/..%5Cacme/review").status_code == 422
    assert client.post("/companies/Con Espacio/apply", json={"token": "x"}).status_code == 422
