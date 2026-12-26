"""Diagnosis, decision and silver endpoints, and isolation between companies."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path)))


@pytest.fixture
def table(client: TestClient, fixtures_dir: Path) -> str:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    headers = {"X-Filename": "ventas.csv"}
    response = client.post("/companies/acme/files", content=content, headers=headers)
    return str(response.json()["tables"][0]["id"])


def _card(client: TestClient, table: str, code: str) -> dict[str, Any]:
    cards = client.get(f"/companies/acme/tables/{table}/diagnosis").json()["cards"]
    return next(c for c in cards if c["finding"]["code"] == code)


def test_full_flow(client: TestClient, table: str) -> None:
    base = f"/companies/acme/tables/{table}"
    diagnosis = client.get(f"{base}/diagnosis").json()
    assert diagnosis["kind"] == "sales"
    assert "rows" not in diagnosis["cards"][0]["finding"]

    finding = _card(client, table, "duplicate_rows")["finding"]["id"]
    body = {"action": "accept"}
    preview = client.post(f"{base}/findings/{finding}/preview", json=body).json()
    assert preview["deleted_rows"] == 2
    assert client.put(f"{base}/findings/{finding}/decision", json=body).status_code == 204
    assert _card(client, table, "duplicate_rows")["decision"]["action"] == "accept"

    summary = client.post(f"{base}/silver").json()
    assert (summary["rows_before"], summary["rows_after"]) == (67, 65)
    assert summary["score_after"]["total"] > summary["score_before"]["total"]

    assert client.delete(f"{base}/findings/{finding}/decision").status_code == 204
    assert _card(client, table, "duplicate_rows")["decision"] is None


def test_rejected_sql_returns_a_translatable_code(client: TestClient, table: str) -> None:
    finding = _card(client, table, "duplicate_rows")["finding"]["id"]
    response = client.put(
        f"/companies/acme/tables/{table}/findings/{finding}/decision",
        json={"action": "edit", "sql": "DROP TABLE target"},
    )
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "sql_operation_not_allowed", "params": {}}}


def test_a_question_needs_an_answer(client: TestClient, table: str) -> None:
    finding = _card(client, table, "coherence_total")["finding"]["id"]
    response = client.put(
        f"/companies/acme/tables/{table}/findings/{finding}/decision", json={"action": "accept"}
    )
    assert response.json()["error"]["code"] == "choose_an_option"


def test_rules_and_audit_script(client: TestClient, table: str) -> None:
    finding = _card(client, table, "duplicate_rows")["finding"]["id"]
    client.put(
        f"/companies/acme/tables/{table}/findings/{finding}/decision",
        json={"action": "accept", "remember": True},
    )
    (rule,) = client.get("/companies/acme/rules").json()
    assert client.delete(f"/companies/acme/rules/{rule['id']}").status_code == 204
    client.post(f"/companies/acme/tables/{table}/silver")
    response = client.get("/companies/acme/audit.sql")
    assert response.headers["content-type"].startswith("application/sql")
    assert "attachment" in response.headers["content-disposition"]
    assert "DELETE FROM" in response.text


def test_several_decisions_are_saved_together_or_not_at_all(client: TestClient, table: str) -> None:
    good = _card(client, table, "duplicate_rows")["finding"]["id"]
    accept = {"action": "accept"}
    items = [
        {"table_id": table, "finding_id": good, "request": accept},
        {"table_id": table, "finding_id": "missing", "request": accept},
    ]
    assert client.put("/companies/acme/decisions", json=items).status_code == 404
    assert _card(client, table, "duplicate_rows")["decision"] is None
    assert client.put("/companies/acme/decisions", json=items[:1]).status_code == 204
    assert _card(client, table, "duplicate_rows")["decision"]["action"] == "accept"


def test_no_endpoint_gives_access_to_another_company(client: TestClient, table: str) -> None:
    finding = _card(client, table, "duplicate_rows")["finding"]["id"]
    client.put(
        f"/companies/acme/tables/{table}/findings/{finding}/decision",
        json={"action": "accept", "remember": True},
    )
    (rule,) = client.get("/companies/acme/rules").json()
    base = f"/companies/otra/tables/{table}"
    body = {"action": "accept"}
    blocked = [
        client.get(f"{base}/preview"),
        client.get(f"{base}/diagnosis"),
        client.post(f"{base}/findings/{finding}/preview", json=body),
        client.put(f"{base}/findings/{finding}/decision", json=body),
        client.delete(f"{base}/findings/{finding}/decision"),
        client.delete("/companies/otra/agent/runs/unknown"),
        client.put(
            "/companies/otra/decisions",
            json=[{"table_id": table, "finding_id": finding, "request": body}],
        ),
        client.post(f"{base}/silver"),
        client.post(f"{base}/explanation", json={"language": "es"}),
        client.delete(f"/companies/otra/rules/{rule['id']}"),
        client.put(
            "/companies/otra/model/months",
            json={"newer_table": "a", "older_table": "b", "add": True},
        ),
    ]
    assert [r.status_code for r in blocked] == [404] * len(blocked)
    assert client.get("/companies/otra/tables").json() == []
    assert client.get("/companies/otra/advice").json()["kinds"] == []
    model = client.get("/companies/otra/model").json()
    assert (model["relations"], model["build"], model["current"]) == ([], None, None)
    assert (model["months"], model["overlaps"]) == ({}, [])
    client.put("/companies/acme/profile", json={"name": "Acme", "color": "#0B6E79"})
    assert client.get("/companies/otra/profile").json() is None
    assert client.get("/companies/otra/personal-data").json() == []
    assert client.post("/companies/otra/model/build", json={}).status_code == 409
    review = client.get("/companies/otra/review").json()
    assert (review["tables"], review["relations"], review["stock_table"]) == ([], [], None)
    assert client.get("/companies/otra/review/changes").json() == []
    for item in client.get("/companies/acme/review").json()["tables"]:
        for card in item["cards"]:
            params = {"key": f"{item['table_id']}_{card['finding']['id']}"}
            assert client.get("/companies/otra/agent/hint", params=params).status_code == 404
            body = {**params, "text": "sí", "language": "es"}
            assert client.post("/companies/otra/agent/reply", json=body).status_code == 404
    token = client.get("/companies/acme/review").json()["token"]
    assert client.post("/companies/otra/apply", json={"token": token}).status_code == 409
    assert client.get("/companies/otra/apply").json() == {"can_undo": False}
    assert client.delete("/companies/otra/apply").status_code == 409
    # Closing the month of another company sees none of acme's files.
    closed = client.post("/companies/otra/close").json()
    assert (closed["closed"], closed["from_rules"]) == (False, 0)
    assert "month_close_started" not in {
        e["action"] for e in client.get("/companies/acme/audit").json()
    }
    assert client.get("/companies/otra/rules").json() == []
    assert [e["action"] for e in client.get("/companies/otra/audit").json()] == [
        "month_close_started"
    ]
    script = client.get("/companies/otra/audit.sql").text.strip().splitlines()
    assert len(script) == 1 and "month_close_started" in script[0]
    # What the register of one says is never seen or compared in the other.
    control = {"month": "2026-03", "total": 1}
    assert client.put("/companies/otra/model/control", json=control).status_code == 204
    assert client.get("/companies/otra/model").json()["control"] is None
    assert "control_total_noted" not in {
        e["action"] for e in client.get("/companies/acme/audit").json()
    }
    asked = {"topic": "sales"}
    answer = client.post("/companies/otra/agent/chat/request", json=asked).json()
    assert [item["key"] for item in answer["sentences"]] == ["chat.no_numbers"]
    assert client.post("/companies/otra/agent/chat", json={"question": "¿?"}).status_code == 503


def test_every_company_route_is_covered_by_the_isolation_test(client: TestClient) -> None:
    """Adding a route without extending the test above must fail."""
    routes = {
        (method.upper(), path)
        for path, operations in client.get("/openapi.json").json()["paths"].items()
        # The operator's panel lists every client on purpose: tests/api/test_operator.py.
        # The login holds no company data: tests/api/test_login.py.
        if path not in ("/health", "/ai", "/operator/companies") and not path.startswith("/auth")
        for method in operations
    }
    company = "/companies/{company_id}"
    table = f"{company}/tables/{{table_id}}"
    assert routes == {
        ("POST", f"{company}/files"),
        ("GET", f"{company}/tables"),
        ("GET", f"{table}/preview"),
        ("GET", f"{table}/diagnosis"),
        ("POST", f"{table}/findings/{{finding_id}}/preview"),
        ("PUT", f"{table}/findings/{{finding_id}}/decision"),
        ("DELETE", f"{table}/findings/{{finding_id}}/decision"),
        ("POST", f"{table}/silver"),
        ("POST", f"{table}/explanation"),
        ("GET", f"{company}/advice"),
        ("GET", f"{company}/model"),
        ("PUT", f"{company}/model/relations"),
        ("PUT", f"{company}/model/months"),
        ("PUT", f"{company}/model/control"),
        ("GET", f"{company}/profile"),
        ("GET", f"{company}/personal-data"),
        ("PUT", f"{company}/profile"),
        ("POST", f"{company}/model/build"),
        ("PUT", f"{company}/decisions"),
        ("GET", f"{company}/agent/hint"),
        ("POST", f"{company}/agent/chat"),
        ("POST", f"{company}/agent/chat/request"),
        ("POST", f"{company}/agent/reply"),
        ("POST", f"{company}/agent/runs"),
        ("POST", f"{company}/agent/runs/{{run_id}}/question"),
        ("DELETE", f"{company}/agent/runs/{{run_id}}"),
        ("GET", f"{company}/review"),
        ("GET", f"{company}/review/changes"),
        ("POST", f"{company}/apply"),
        ("GET", f"{company}/apply"),
        ("DELETE", f"{company}/apply"),
        ("POST", f"{company}/close"),
        ("GET", f"{company}/rules"),
        ("DELETE", f"{company}/rules/{{rule_id}}"),
        ("GET", f"{company}/audit"),
        ("GET", f"{company}/audit.sql"),
        ("GET", f"{company}/backup.zip"),
        ("POST", f"{company}/restore"),
        ("GET", f"{company}/warehouse"),
        ("POST", f"{company}/warehouse"),
        ("DELETE", f"{company}"),
    }


def test_the_backup_is_a_zip_of_one_company(client: TestClient) -> None:
    import io
    import zipfile

    sales = b"Fecha,Total\n15/03/2026,5\n"
    client.post("/companies/acme/files", content=sales, headers={"X-Filename": "v.csv"})
    response = client.get("/companies/acme/backup.zip")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert "DataGuia-acme-" in response.headers["content-disposition"]
    names = zipfile.ZipFile(io.BytesIO(response.content)).namelist()
    assert "originales/v.csv" in names
    other = zipfile.ZipFile(io.BytesIO(client.get("/companies/otra/backup.zip").content))
    assert not [n for n in other.namelist() if n.startswith("originales/")]


def test_a_backup_is_restored_into_an_empty_company(client: TestClient) -> None:
    sales = b"Fecha,Total\n15/03/2026,5\n"
    client.post("/companies/acme/files", content=sales, headers={"X-Filename": "v.csv"})
    backup = client.get("/companies/acme/backup.zip").content
    # Not over a company that has data.
    response = client.post("/companies/acme/restore", content=backup)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "restore_not_empty"
    assert client.delete("/companies/acme", params={"confirm": "acme"}).status_code == 200
    response = client.post("/companies/nueva/restore", content=backup)
    assert response.status_code == 201
    assert response.json() == {"files": 1, "tables": 1}
    assert [t["row_count"] for t in client.get("/companies/nueva/tables").json()] == [1]


def test_a_broken_zip_says_so(client: TestClient) -> None:
    response = client.post("/companies/acme/restore", content=b"not a zip")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "restore_damaged"


def test_the_demo_never_restores(tmp_path: Path) -> None:
    from dataguia.llm.config import LLMConfig
    from dataguia.settings import DemoConfig
    from dataguia.storage.demo import new_company

    settings = Settings(data_dir=tmp_path, demo=DemoConfig(enabled=True), llm=LLMConfig())
    demo = TestClient(create_app(settings))
    response = demo.post(f"/companies/{new_company()}/restore", content=b"PK")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "restore_demo"


def test_without_a_business_database_sending_says_so(client: TestClient) -> None:
    status = client.get("/companies/acme/warehouse").json()
    assert status == {"configured": False, "target": None, "schema_name": "dataguia_acme"}
    response = client.post("/companies/acme/warehouse")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "warehouse_not_configured"


def test_deleting_a_company_needs_its_name(client: TestClient) -> None:
    sales = b"Fecha,Total\n15/03/2026,5\n"
    client.post("/companies/acme/files", content=sales, headers={"X-Filename": "v.csv"})
    wrong = client.delete("/companies/acme", params={"confirm": "otra"})
    assert wrong.status_code == 422
    assert wrong.json()["error"]["code"] == "delete_not_confirmed"
    assert client.get("/companies/acme/tables").json()
    done = client.delete("/companies/acme", params={"confirm": "acme"})
    assert done.status_code == 200
    assert done.json()["files"] == 1
    assert client.get("/companies/acme/tables").json() == []
