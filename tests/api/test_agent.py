"""Agent endpoints."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings
from tests.agent.test_agent import FakeModel

RUNS = "/companies/acme/agent/runs"


@pytest.fixture
def client(tmp_path: Path, fixtures_dir: Path) -> TestClient:
    client = TestClient(create_app(Settings(data_dir=tmp_path), llm=FakeModel()))
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    for company in ("acme", "otra"):
        client.post(
            f"/companies/{company}/files", content=content, headers={"X-Filename": "a.xlsx"}
        )
    return client


def test_plan_ask_and_stop(client: TestClient) -> None:
    assert client.get("/ai").json()["agent"]
    run = client.post(RUNS, json={"language": "es"}).json()
    key = run["items"][1]["key"]
    url = f"{RUNS}/{run['id']}"
    answer = client.post(f"{url}/question", json={"key": key}).json()
    assert (answer["key"], answer["choice"]) == (key, "ask_user")
    again = client.post(f"{url}/question", json={"key": key})
    assert (again.status_code, again.json()["error"]["code"]) == (409, "agent_limit")
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404


def test_the_run_belongs_to_its_company(client: TestClient) -> None:
    run = client.post(RUNS, json={"language": "es"}).json()
    other = f"/companies/otra/agent/runs/{run['id']}"
    key = run["items"][0]["key"]
    assert client.post(f"{other}/question", json={"key": key}).status_code == 404
    assert client.delete(other).status_code == 404


def test_without_ai(tmp_path: Path) -> None:
    client = TestClient(create_app(Settings(data_dir=tmp_path)))
    response = client.post(RUNS, json={"language": "es"})
    assert (response.status_code, response.json()["error"]["code"]) == (503, "ai_disabled")
    assert not client.get("/ai").json()["agent"]
