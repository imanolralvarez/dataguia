"""The full backup: everything a company has, ready to keep or to open in Power BI."""

import datetime as dt
import hashlib
import io
import json
import zipfile
from pathlib import Path

import polars as pl
import pytest

from dataguia.container import Container
from dataguia.modeling.decisions import Action, DecisionRequest, TableDecision, safe_cards
from dataguia.modeling.gold_models import RelationRequest
from dataguia.settings import Settings
from dataguia.storage.backup import safe_for_excel


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _applied(container: Container, fixtures_dir: Path) -> bytes:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    container.uploads.load("acme", "ana", "abarrotería.xlsx", content)
    review = container.review.review("acme")
    accept = DecisionRequest(action=Action.ACCEPT)
    decisions = [
        TableDecision(table_id=t.table_id, finding_id=c.finding.id, request=accept)
        for t in review.tables
        for c in safe_cards(t)
    ]
    container.cleaning.decide_many("acme", "ana", decisions)
    for item in container.review.review("acme").relations:
        r = item.relation
        request = RelationRequest(
            left_table=r.left_table,
            left_column=r.left_column,
            right_table=r.right_table,
            right_column=r.right_column,
            accepted=True,
        )
        container.gold.decide_relation("acme", "ana", request)
    token = container.review.review("acme").token
    container.review.apply("acme", "ana", dt.date(2026, 3, 31), token)
    return content


def _zip(container: Container) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(container.backup.build("acme", "ana")))


def test_everything_is_in_the_backup(container: Container, fixtures_dir: Path) -> None:
    original = _applied(container, fixtures_dir)
    backup = _zip(container)
    names = set(backup.namelist())
    # The original file, byte by byte, with the name it was uploaded with.
    assert backup.read("originales/abarrotería.xlsx") == original
    assert {"LEEME.txt", "manifest.json", "bitacora.sql"} <= names
    assert any(n.startswith("tablas_limpias/") and n.endswith(".csv") for n in names)
    manifest = json.loads(backup.read("manifest.json"))
    assert manifest["company"] == "acme"
    assert manifest["files"][0]["sha256"] == hashlib.sha256(original).hexdigest()
    built = container.gold.status("acme").current
    assert built is not None
    for table, rows in built.tables.items():
        # Parquet keeps the types for Power BI; the CSV opens in Excel.
        frame = pl.read_parquet(io.BytesIO(backup.read(f"modelo/{table}.parquet")))
        assert frame.height == rows
        assert f"modelo/{table}.csv" in names
        assert manifest["model"][table] == rows
    assert "DELETE FROM" in backup.read("bitacora.sql").decode()


def test_internal_columns_stay_out(container: Container, fixtures_dir: Path) -> None:
    _applied(container, fixtures_dir)
    backup = _zip(container)
    for name in backup.namelist():
        if name.endswith(".csv"):
            header = backup.read(name).decode("utf-8-sig").splitlines()[0]
            assert "_dg_" not in header


def test_a_company_only_gets_its_own_data(container: Container, fixtures_dir: Path) -> None:
    _applied(container, fixtures_dir)
    container.uploads.load("otra", "ana", "otra.csv", b"Fecha,Total\n15/03/2026,5\n")
    other = zipfile.ZipFile(io.BytesIO(container.backup.build("otra", "ana")))
    assert [n for n in other.namelist() if n.startswith("originales/")] == ["originales/otra.csv"]
    assert not [n for n in other.namelist() if n.startswith("modelo/")]


def test_the_backup_goes_in_the_log(container: Container, fixtures_dir: Path) -> None:
    _applied(container, fixtures_dir)
    container.backup.build("acme", "ana")
    assert container.audit.list("acme")[-1].action == "backup_made"


def test_two_files_with_the_same_name_keep_both(container: Container) -> None:
    container.uploads.load("acme", "ana", "ventas.csv", b"Fecha,Total\n15/03/2026,5\n")
    container.uploads.load("acme", "ana", "ventas.csv", b"Fecha,Total\n16/03/2026,6\n")
    originals = [n for n in _zip(container).namelist() if n.startswith("originales/")]
    assert len(originals) == len(set(originals)) == 2


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('=HYPERLINK("x")', '\'=HYPERLINK("x")'),
        ("+1", "'+1"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("Arroz", "Arroz"),
        (None, None),
    ],
)
def test_text_never_becomes_a_formula_in_excel(value: str | None, expected: str | None) -> None:
    frame = pl.DataFrame({"name": [value], "total": [5]})
    assert safe_for_excel(frame)["name"][0] == expected


# ---------------------------------------------------------------- deleting a company


def test_deleting_a_company_leaves_nothing_of_it(container: Container, fixtures_dir: Path) -> None:
    _applied(container, fixtures_dir)
    container.uploads.load("otra", "ana", "otra.csv", b"Fecha,Total\n15/03/2026,5\n")
    root = container.workspace("acme").root
    assert root.exists()
    removed = container.backup.delete("acme", "ana", confirm="acme")
    assert removed.files == 1
    assert not root.exists()
    assert container.uploads.list_tables("acme") == []
    assert container.gold.status("acme").current is None
    # Only one line stays, saying it was deleted, without any data.
    entries = container.audit.list("acme")
    assert [e.action for e in entries] == ["company_deleted"]
    # The other company is untouched.
    assert len(container.uploads.list_tables("otra")) == 1


def test_deleting_needs_the_exact_name(container: Container) -> None:
    from dataguia.storage.backup import DeleteNotConfirmedError

    container.uploads.load("acme", "ana", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    with pytest.raises(DeleteNotConfirmedError):
        container.backup.delete("acme", "ana", confirm="ACME ")
    assert len(container.uploads.list_tables("acme")) == 1
