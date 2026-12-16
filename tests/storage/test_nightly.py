"""Once a day, every company's backup in a dated folder; old days go, the rest stays."""

import datetime as dt
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import BackupConfig, Settings
from dataguia.storage.nightly import NIGHTLY_USER, NightlyBackup

# 03:00 UTC is still the 13th in Panama: the folder carries the business's day, not UTC's.
NOW = dt.datetime(2026, 12, 14, 3, 0, tzinfo=dt.UTC)
SALES = b"Fecha,SKU,Cantidad,Total\n15/03/2026,A1,1,5.00\n"


def _nightly(folder: Path, companies: list[str], calls: list[str]) -> NightlyBackup:
    def build(company: str, user: str) -> bytes:
        assert user == NIGHTLY_USER
        calls.append(company)
        if company == "rota":
            raise RuntimeError("broken")
        return b"zip"

    return NightlyBackup(folder, lambda: companies, build, 14, "America/Panama")


def test_one_folder_a_day_with_every_company(tmp_path: Path) -> None:
    calls: list[str] = []
    nightly = _nightly(tmp_path, ["sol", "rota", "luna"], calls)
    day = nightly.run_once(NOW)
    assert day == tmp_path / "2026-12-13"
    # A broken company is logged and skipped; the others still get their backup.
    assert sorted(p.name for p in day.iterdir()) == ["luna.zip", "sol.zip"]
    assert nightly.run_once(NOW + dt.timedelta(hours=1)) is None
    assert calls == ["sol", "rota", "luna"]


def test_old_days_are_deleted_and_foreign_folders_kept(tmp_path: Path) -> None:
    for name in ("2026-11-28", "2026-11-29", "fotos"):
        (tmp_path / name).mkdir()
    _nightly(tmp_path, [], []).run_once(NOW)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2026-11-29", "2026-12-13", "fotos"]


def test_a_half_made_day_is_made_again(tmp_path: Path) -> None:
    (tmp_path / "2026-12-13.incompleto").mkdir()
    day = _nightly(tmp_path, ["sol"], []).run_once(NOW)
    assert day is not None
    assert [p.name for p in tmp_path.iterdir()] == ["2026-12-13"]


def test_the_api_writes_real_backups(tmp_path: Path) -> None:
    folder = tmp_path / "respaldos"
    settings = Settings(data_dir=tmp_path / "data", backup=BackupConfig(dir=folder))
    app = create_app(settings)
    with TestClient(app) as client:
        client.post("/companies/sol/files", content=SALES, headers={"X-Filename": "v.csv"})
        nightly = app.state.container.nightly_backup
        # Far from today: the API's own thread may have just written today's folder.
        day = nightly.run_once(NOW + dt.timedelta(days=1000))
        with zipfile.ZipFile(day / "sol.zip") as backup:
            assert any(name.endswith("v.csv") for name in backup.namelist())
        users = {entry["user"] for entry in client.get("/companies/sol/audit").json()}
        assert NIGHTLY_USER in users


def test_a_folder_problem_is_logged_and_the_next_check_works(tmp_path: Path) -> None:
    # A file where the folder should be: like a folder the app may not write to.
    folder = tmp_path / "respaldos"
    folder.write_text("not a folder")
    nightly = _nightly(folder, ["sol"], [])
    assert nightly.run_safely() is None
    folder.unlink()
    assert nightly.run_safely() is not None
