"""Gold layer endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.i18n import get_translator
from dataguia.settings import Locale, Settings

SALES = b"Fecha,SKU,Cantidad,Total\n15/03/2026,A1,1,5.00\n16/03/2026,A2,2,6.50\n"
STOCK = b"SKU,Producto,Existencias\nA1,Arroz,10\nA2,Aceite,20\n"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path)))


def _clean(client: TestClient, name: str, content: bytes) -> None:
    headers = {"X-Filename": name}
    response = client.post("/companies/acme/files", content=content, headers=headers)
    base = f"/companies/acme/tables/{response.json()['tables'][0]['id']}"
    for card in client.get(f"{base}/diagnosis").json()["cards"]:
        finding = card["finding"]
        if any(option["is_default"] for option in finding["options"]):
            url = f"{base}/findings/{finding['id']}/decision"
            client.put(url, json={"action": "accept"})
    client.post(f"{base}/silver")


def test_full_flow(client: TestClient) -> None:
    _clean(client, "ventas.csv", SALES)
    _clean(client, "inventario.csv", STOCK)
    status = client.get("/companies/acme/model").json()
    assert [p["code"] for p in status["problems"]] == ["relation_pending"]
    relation = status["relations"][0]["relation"]
    keys = ("left_table", "left_column", "right_table", "right_column")
    body = {**{key: relation[key] for key in keys}, "accepted": True}
    assert client.put("/companies/acme/model/relations", json=body).status_code == 204
    built = client.post("/companies/acme/model/build", json={"stock_date": "2026-03-31"}).json()
    assert built["problems"] == []
    assert built["current"]["published"]
    metrics = {m["id"]: m["value"] for m in built["current"]["metrics"]}
    assert (metrics["net_sales"], metrics["stock_units"]) == (11.5, 30)


def test_not_ready(client: TestClient) -> None:
    response = client.post("/companies/acme/model/build", json={})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "model_not_ready"


def test_unknown_relation(client: TestClient) -> None:
    body = {
        "left_table": "a",
        "left_column": "b",
        "right_table": "c",
        "right_column": "d",
        "accepted": True,
    }
    assert client.put("/companies/acme/model/relations", json=body).status_code == 404


def test_months_that_overlap_are_asked(client: TestClient) -> None:
    _clean(client, "ventas.csv", SALES)
    _clean(client, "ventas_corregidas.csv", SALES)
    (overlap,) = client.get("/companies/acme/model").json()["overlaps"]
    assert overlap["add"] is None
    body = {"newer_table": overlap["newer_table"], "older_table": overlap["older_table"]}
    url = "/companies/acme/model/months"
    assert client.put(url, json={**body, "add": True}).status_code == 204
    assert client.get("/companies/acme/model").json()["overlaps"][0]["add"] is True
    assert client.put(url, json={**body, "older_table": "otra", "add": True}).status_code == 404


def test_every_column_of_the_model_has_a_meaning(client: TestClient) -> None:
    _clean(client, "ventas.csv", SALES)
    built = client.post("/companies/acme/model/build", json={}).json()
    for catalog in get_translator().catalogs.values():
        for entry in built["current"]["dictionary"]:
            assert f"dictionary.{entry['column']}" in catalog
    assert Locale.EN in get_translator().catalogs


def test_the_month_is_compared_with_the_register(client: TestClient) -> None:
    _clean(client, "ventas.csv", SALES)
    client.post("/companies/acme/model/build", json={})
    url = "/companies/acme/model/control"
    assert client.put(url, json={"month": "2026-03", "total": 11.5}).status_code == 204
    control = client.get("/companies/acme/model").json()["control"]
    assert (control["month"], control["report"], control["control"]) == ("2026-03", 11.5, 11.5)


@pytest.mark.parametrize("month", ["2026-13", "2026-3", "marzo", "2026-03-01", ""])
def test_a_month_that_is_not_one_is_refused(client: TestClient, month: str) -> None:
    url = "/companies/acme/model/control"
    assert client.put(url, json={"month": month, "total": 1}).status_code == 422
    assert client.get("/companies/acme/audit").json() == []


@pytest.mark.parametrize("total", ["NaN", "Infinity", "-Infinity", '"mil"'])
def test_a_total_that_is_not_a_number_is_refused(client: TestClient, total: str) -> None:
    response = client.put(
        "/companies/acme/model/control",
        content=f'{{"month": "2026-03", "total": {total}}}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert client.get("/companies/acme/audit").json() == []
