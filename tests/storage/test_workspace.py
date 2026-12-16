"""Each company has its own folder and its own locked-down DuckDB database."""

from pathlib import Path
from typing import Any

import duckdb
import pytest

from dataguia.storage.workspace import InvalidCompanyIdError, Workspace


@pytest.mark.parametrize("company_id", ["acme", "tienda-01", "a", "la_bodega"])
def test_valid_company_ids(tmp_path: Path, company_id: str) -> None:
    workspace = Workspace(tmp_path, company_id)
    assert workspace.root == tmp_path / "companies" / company_id


@pytest.mark.parametrize(
    "company_id",
    ["", "..", "../otra", "a/b", "a\\b", "C:", "A", "con", "nul", "-a", "x" * 64, "a b", "a\n"],
)
def test_dangerous_company_ids_are_rejected(tmp_path: Path, company_id: str) -> None:
    with pytest.raises(InvalidCompanyIdError):
        Workspace(tmp_path, company_id)


def test_companies_do_not_share_tables(tmp_path: Path) -> None:
    with Workspace(tmp_path, "uno").connect() as con:
        con.execute("CREATE TABLE bronze.secreto AS SELECT 1 AS x")
    with Workspace(tmp_path, "dos").connect() as con, pytest.raises(duckdb.CatalogException):
        con.execute("SELECT * FROM bronze.secreto")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_csv('{file}')",
        "SELECT * FROM read_text('{file}')",
        "SELECT * FROM '{file}'",
        "COPY (SELECT 1) TO '{file}.out'",
        "ATTACH '{file}.db'",
        "INSTALL httpfs",
        "LOAD httpfs",
        "SET enable_external_access = true",
        "SET lock_configuration = false",
        "EXPORT DATABASE '{file}.d'",
    ],
)
def test_the_engine_cannot_leave_its_database(tmp_path: Path, sql: str) -> None:
    file = tmp_path / "secreto.csv"
    file.write_text("a\n1\n", encoding="utf-8")
    with Workspace(tmp_path, "uno").connect() as con, pytest.raises(duckdb.Error):
        con.execute(sql.format(file=file.as_posix()))


def test_local_python_variables_are_not_visible_to_sql(tmp_path: Path) -> None:
    secreto = duckdb.sql("SELECT 1 AS x")
    with Workspace(tmp_path, "uno").connect() as con, pytest.raises(duckdb.CatalogException):
        con.execute("SELECT * FROM secreto")
    assert secreto is not None


def _busy(monkeypatch: pytest.MonkeyPatch, times: int) -> list[float]:
    """Another program holds the file for the first ``times`` tries. Returns the waits."""
    real = duckdb.connect
    waits: list[float] = []
    left = iter(range(times))

    def connect(*args: Any, **kwargs: Any) -> duckdb.DuckDBPyConnection:
        if next(left, None) is not None:
            raise duckdb.IOException("being used by another process")
        return real(*args, **kwargs)

    monkeypatch.setattr("dataguia.storage.workspace.duckdb.connect", connect)
    monkeypatch.setattr("dataguia.storage.workspace.time.sleep", waits.append)
    return waits


def test_a_file_busy_for_a_moment_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits = _busy(monkeypatch, times=2)
    with Workspace(tmp_path, "acme").connect() as con:
        assert con.execute("SELECT 1").fetchone() == (1,)
    assert len(waits) == 2


def test_a_file_that_stays_busy_still_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits = _busy(monkeypatch, times=100)
    with pytest.raises(duckdb.IOException), Workspace(tmp_path, "acme").connect():
        pass
    assert sum(waits) < 1
