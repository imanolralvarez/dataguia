"""The operator's panel lists every client, and never in the demo."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings

SALES = b"Fecha,SKU,Cantidad,Total\n15/03/2026,ARROZ-SECRETO,1,5.00\n16/03/2026,A2,2,6.50\n"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path)))


def _upload(client: TestClient, company: str) -> str:
    headers = {"X-Filename": "ventas.csv"}
    response = client.post(f"/companies/{company}/files", content=SALES, headers=headers)
    return str(response.json()["tables"][0]["id"])


def _clean(client: TestClient, company: str) -> None:
    base = f"/companies/{company}/tables/{_upload(client, company)}"
    for card in client.get(f"{base}/diagnosis").json()["cards"]:
        finding = card["finding"]
        if any(option["is_default"] for option in finding["options"]):
            client.put(f"{base}/findings/{finding['id']}/decision", json={"action": "accept"})
    client.post(f"{base}/silver")


def test_three_clients_each_in_its_state(client: TestClient) -> None:
    body = {"name": "Farmacia Sin Archivos", "color": "#4263EB"}
    client.put("/companies/farmacia/profile", json=body)
    _upload(client, "abarroteria")
    _clean(client, "ferreteria")
    client.post("/companies/ferreteria/model/build", json={})
    client.get("/companies/ferreteria/backup.zip")

    response = client.get("/operator/companies")
    assert response.status_code == 200
    clients = {item["company_id"]: item for item in response.json()}
    assert {key: item["state"] for key, item in clients.items()} == {
        "abarroteria": "to_review",
        "farmacia": "empty",
        "ferreteria": "ready",
    }
    assert clients["farmacia"]["name"] == "Farmacia Sin Archivos"
    assert clients["farmacia"]["files"] == 0
    assert clients["abarroteria"]["files"] == 1
    assert clients["ferreteria"]["last_month"] == "2026-03"
    assert clients["ferreteria"]["net_sales"] == 11.5
    assert clients["ferreteria"]["last_backup"] is not None
    assert clients["abarroteria"]["last_backup"] is None
    # A summary, never what is inside the files.
    assert "ARROZ-SECRETO" not in response.text


def test_the_demo_has_no_panel(tmp_path: Path) -> None:
    from dataguia.llm.config import LLMConfig
    from dataguia.settings import DemoConfig

    settings = Settings(data_dir=tmp_path, demo=DemoConfig(enabled=True), llm=LLMConfig())
    assert TestClient(create_app(settings)).get("/operator/companies").status_code == 404
