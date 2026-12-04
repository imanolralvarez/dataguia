"""The public demo: private temporary companies, swept when idle, no data leaves."""

import datetime as dt
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from dataguia.api.main import create_app
from dataguia.container import Container
from dataguia.llm.config import LLMConfig, ProviderKind
from dataguia.settings import DemoConfig, Settings
from dataguia.storage.demo import is_demo, new_company

CSV = b"Fecha,Producto,Total\n01/03/2026,Arroz,3.00\n"
ON = DemoConfig(enabled=True, keep_hours=2)


def _settings(tmp_path: Path, demo: DemoConfig = ON) -> Settings:
    # The AI is set on purpose: a local .env may turn it on.
    return Settings(data_dir=tmp_path, demo=demo, llm=LLMConfig())


def _age(folder: Path, hours: float) -> None:
    """Make every file in the folder look untouched for ``hours``."""
    then = (dt.datetime.now(dt.UTC) - dt.timedelta(hours=hours)).timestamp()
    for path in [folder, *folder.rglob("*")]:
        os.utime(path, (then, then))


def test_demo_names_are_unguessable_and_recognized() -> None:
    names = {new_company() for _ in range(50)}
    assert len(names) == 50
    assert all(is_demo(name) for name in names)
    assert not is_demo("mi-empresa")
    assert not is_demo("demo-")
    assert not is_demo("demo-abc")


def test_an_idle_demo_company_is_swept_and_a_recent_one_stays(tmp_path: Path) -> None:
    container = Container(_settings(tmp_path))
    idle, busy = new_company(), new_company()
    for company in (idle, busy):
        container.uploads.load(company, "ana", "v.csv", CSV)
    _age(container.workspace(idle).root, hours=3)
    assert container.demo_sweeper.sweep() == [idle]
    assert not container.workspace(idle).root.exists()
    assert container.workspace(busy).root.exists()


def test_the_sweep_never_touches_a_company_the_demo_did_not_make(tmp_path: Path) -> None:
    container = Container(_settings(tmp_path))
    container.uploads.load("mi-empresa", "ana", "v.csv", CSV)
    _age(container.workspace("mi-empresa").root, hours=100)
    assert container.demo_sweeper.sweep() == []
    assert container.workspace("mi-empresa").root.exists()


def test_the_demo_runs_without_ai_and_without_a_business_database(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="without AI"):
        Settings(data_dir=tmp_path, demo=ON, llm=LLMConfig(provider=ProviderKind.OLLAMA))
    with pytest.raises(ValidationError, match="database"):
        Settings(
            data_dir=tmp_path,
            demo=ON,
            llm=LLMConfig(),
            warehouse_url=SecretStr("postgresql://u:p@localhost/db"),
        )


def test_the_demo_api_only_opens_demo_companies(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path))) as client:
        assert client.get("/companies/mi-empresa/tables").status_code == 422
        assert client.get(f"/companies/{new_company()}/tables").status_code == 200


def test_outside_the_demo_any_valid_company_works(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path, DemoConfig()))) as client:
        assert client.get("/companies/mi-empresa/tables").status_code == 200


def test_the_api_sweeps_when_it_starts(tmp_path: Path) -> None:
    container = Container(_settings(tmp_path))
    old = new_company()
    container.uploads.load(old, "ana", "v.csv", CSV)
    _age(container.workspace(old).root, hours=5)
    with TestClient(create_app(_settings(tmp_path))):
        assert not container.workspace(old).root.exists()


def test_a_full_demo_refuses_uploads_until_idle_spaces_go(tmp_path: Path) -> None:
    """Endless demo spaces can't fill the disk: they all share one limit."""
    full = DemoConfig(enabled=True, max_total_mb=1)
    settings = Settings(data_dir=tmp_path, demo=full, llm=LLMConfig())
    hog = tmp_path / "companies" / new_company()
    hog.mkdir(parents=True)
    (hog / "big.bin").write_bytes(b"0" * 2 * 1024 * 1024)
    upload = {"X-Filename": "v.csv"}
    with TestClient(create_app(settings)) as client:
        answer = client.post(f"/companies/{new_company()}/files", content=CSV, headers=upload)
        assert answer.status_code == 503
        assert answer.json()["error"]["code"] == "demo_full"
        _age(hog, hours=3)
        answer = client.post(f"/companies/{new_company()}/files", content=CSV, headers=upload)
        assert answer.status_code == 201
    assert not hog.exists()
