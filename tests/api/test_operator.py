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


def _upload(client: TestClient, company: str, sales: bytes = SALES) -> str:
    headers = {"X-Filename": "ventas.csv"}
    response = client.post(f"/companies/{company}/files", content=sales, headers=headers)
    return str(response.json()["tables"][0]["id"])


def _clean(client: TestClient, company: str, sales: bytes = SALES) -> None:
    base = f"/companies/{company}/tables/{_upload(client, company, sales)}"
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
        # Its last month is March: it waits for the file of the month that just ended.
        "ferreteria": "waiting",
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


def test_a_client_with_last_months_numbers_is_closed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import datetime as dt

    from dataguia.api import operator

    monkeypatch.setattr(operator, "local_day", lambda **_: dt.date(2026, 4, 3))
    # March 31 without sales: the shop may have been closed, the month counts.
    _clean(client, "ferreteria", SALES.replace(b"16/03", b"30/03"))
    response = client.post("/companies/ferreteria/close")
    assert response.status_code == 200
    assert response.json()["closed"] is True
    (item,) = client.get("/operator/companies").json()
    assert item["state"] == "ready"
    assert item["last_close_minutes"] == response.json()["minutes"]
    audit = client.get("/companies/ferreteria/audit").json()
    assert [e["action"] for e in audit][-1] == "month_close_finished"
    # The next month's file is in but not applied: work to do, not a wait.
    _upload(client, "ferreteria")
    (item,) = client.get("/operator/companies").json()
    assert item["state"] == "outdated"


def test_a_file_cut_mid_month_is_not_a_closed_month(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import datetime as dt

    from dataguia.api import operator

    monkeypatch.setattr(operator, "local_day", lambda **_: dt.date(2026, 4, 3))
    _clean(client, "ferreteria")
    client.post("/companies/ferreteria/close")
    (item,) = client.get("/operator/companies").json()
    assert item["state"] == "cut"
    assert item["last_day"] == "2026-03-16"


def test_a_month_that_does_not_match_the_register_is_not_closed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import datetime as dt

    from dataguia.api import operator

    monkeypatch.setattr(operator, "local_day", lambda **_: dt.date(2026, 4, 3))
    _clean(client, "ferreteria", SALES.replace(b"16/03", b"31/03"))
    client.post("/companies/ferreteria/close")
    url = "/companies/ferreteria/model/control"
    states = {}
    for total in (None, 11.5, 20):
        client.put(url, json={"month": "2026-03", "total": total})
        (item,) = client.get("/operator/companies").json()
        states[total] = item["state"], item["control"]["control"]
    # Not comparing is allowed: only a difference keeps the month open.
    assert states == {None: ("ready", None), 11.5: ("ready", 11.5), 20: ("mismatch", 20)}


def test_a_file_cut_mid_month_says_so_even_if_it_does_not_match(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import datetime as dt

    from dataguia.api import operator

    monkeypatch.setattr(operator, "local_day", lambda **_: dt.date(2026, 4, 3))
    _clean(client, "ferreteria")
    client.post("/companies/ferreteria/close")
    client.put("/companies/ferreteria/model/control", json={"month": "2026-03", "total": 20})
    (item,) = client.get("/operator/companies").json()
    # The missing days explain the difference: that is what to fix first.
    assert item["state"] == "cut"


def test_a_close_with_questions_says_what_is_left(client: TestClient) -> None:
    _upload(client, "abarroteria")
    body = client.post("/companies/abarroteria/close").json()
    assert body["closed"] is False
    assert body["pending"]
    assert body["finished_at"] is None


def test_the_demo_has_no_panel(tmp_path: Path) -> None:
    from dataguia.llm.config import LLMConfig
    from dataguia.settings import DemoConfig

    settings = Settings(data_dir=tmp_path, demo=DemoConfig(enabled=True), llm=LLMConfig())
    assert TestClient(create_app(settings)).get("/operator/companies").status_code == 404
