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
from dataguia.modeling.gold_models import ControlRequest, RelationRequest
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


# ---------------------------------------------------------------- restoring a backup


def _tables_of(container: Container, company: str) -> dict[str, pl.DataFrame]:
    with container.workspace(company).connect() as con:
        names = con.execute(
            "SELECT schema_name, table_name FROM duckdb_tables() ORDER BY 1, 2"
        ).fetchall()
        return {f"{s}.{t}": con.sql(f'SELECT * FROM "{s}"."{t}"').pl() for s, t in names}


def _rewrite(content: bytes, change: dict[str, bytes]) -> bytes:
    """The same zip with some entries replaced."""
    source = zipfile.ZipFile(io.BytesIO(content))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for name in source.namelist():
            target.writestr(name, change.get(name, source.read(name)))
    return out.getvalue()


def test_a_backup_comes_back_whole(container: Container, fixtures_dir: Path) -> None:
    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    before = _tables_of(container, "acme")
    original = container.gold.status("acme").current
    rules = container.cleaning.list_rules("acme")
    tables = container.uploads.list_tables("acme")
    assert container.snapshots.can_restore("acme")
    # Lost: the company is gone. It comes back under a new name.
    container.backup.delete("acme", "ana", confirm="acme")
    result = container.backup.restore("acme-2", "ana", content)
    assert result.files == 1
    # Every layer, row by row, with the app's own columns.
    after = _tables_of(container, "acme-2")
    assert before.keys() == after.keys()
    assert result.tables == len(before)
    for name, frame in before.items():
        assert after[name].equals(frame), name
    # The same numbers, decisions, tables and original file.
    restored = container.gold.status("acme-2").current
    assert original is not None and restored is not None
    assert restored.metrics == original.metrics
    assert container.cleaning.list_rules("acme-2") == rules
    assert container.uploads.list_tables("acme-2") == tables
    assert container.audit.list("acme-2")[-1].action == "backup_restored"
    # Undo still knows what the last apply was, and nothing of acme came back.
    assert container.snapshots.can_restore("acme-2")
    assert container.uploads.list_tables("acme") == []


def test_the_total_of_the_register_comes_back_too(container: Container, fixtures_dir: Path) -> None:
    _applied(container, fixtures_dir)
    before = container.gold.status("acme").control
    assert before is not None
    request = ControlRequest(month=before.month, total=before.report)
    container.gold.note_control("acme", "ana", request)
    content = container.backup.build("acme", "ana")
    container.backup.delete("acme", "ana", confirm="acme")
    assert container.gold.status("acme").control is None
    container.backup.restore("nueva", "ana", content)
    after = container.gold.status("nueva").control
    assert after is not None and after.matches is True


def test_restoring_on_another_computer(tmp_path: Path, fixtures_dir: Path) -> None:
    here = Container(Settings(data_dir=tmp_path / "here"))
    _applied(here, fixtures_dir)
    content = here.backup.build("acme", "ana")
    there = Container(Settings(data_dir=tmp_path / "there"))
    there.backup.restore("acme", "ana", content)
    assert _tables_of(there, "acme").keys() == _tables_of(here, "acme").keys()
    assert there.snapshots.can_restore("acme")


def test_restoring_never_overwrites(container: Container, fixtures_dir: Path) -> None:
    from dataguia.storage.backup import RestoreError

    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    container.uploads.load("otra", "ana", "v.csv", b"Fecha,Total\n15/03/2026,5\n")
    with pytest.raises(RestoreError, match="restore_not_empty"):
        container.backup.restore("otra", "ana", content)
    assert len(container.uploads.list_tables("otra")) == 1


def test_the_same_company_twice_is_refused(container: Container, fixtures_dir: Path) -> None:
    from dataguia.storage.backup import RestoreError

    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    # acme is still here with the same ids: nothing is half written.
    with pytest.raises(RestoreError, match="restore_ids_taken"):
        container.backup.restore("acme-2", "ana", content)
    assert container.uploads.list_tables("acme-2") == []
    assert not container.workspace("acme-2").root.exists()


def test_a_damaged_backup_is_refused(container: Container, fixtures_dir: Path) -> None:
    from dataguia.storage.backup import RestoreError

    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    names = zipfile.ZipFile(io.BytesIO(content)).namelist()
    parquet = next(n for n in names if n.startswith("restaurar/gold/"))
    for change in (
        {parquet: b"not parquet"},
        {"originales/abarrotería.xlsx": b"other bytes"},
        {"restaurar/metadatos.json": b"{}"},
    ):
        with pytest.raises(RestoreError, match="restore_damaged"):
            container.backup.restore("acme-2", "ana", _rewrite(content, change))
    with pytest.raises(RestoreError, match="restore_damaged"):
        container.backup.restore("acme-2", "ana", b"not a zip")
    assert not container.workspace("acme-2").root.exists()


def test_names_outside_the_backup_are_refused(container: Container, fixtures_dir: Path) -> None:
    from dataguia.storage.backup import RestoreError

    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    archive = zipfile.ZipFile(io.BytesIO(content))
    manifest = json.loads(archive.read("manifest.json"))
    evil = "restaurar/gold/../../x.parquet"
    manifest["restore"]["sha256"][evil] = hashlib.sha256(b"x").hexdigest()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        for name in archive.namelist():
            data = json.dumps(manifest).encode() if name == "manifest.json" else archive.read(name)
            target.writestr(name, data)
        target.writestr(evil, b"x")
    with pytest.raises(RestoreError, match="restore_damaged"):
        container.backup.restore("acme-2", "ana", out.getvalue())


def test_an_old_backup_is_refused(container: Container, fixtures_dir: Path) -> None:
    from dataguia.storage.backup import RestoreError

    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(content)).read("manifest.json"))
    del manifest["restore"]
    old = _rewrite(content, {"manifest.json": json.dumps(manifest).encode()})
    with pytest.raises(RestoreError, match="restore_old_backup"):
        container.backup.restore("acme-2", "ana", old)


def test_another_version_is_refused(container: Container, fixtures_dir: Path) -> None:
    from dataguia.storage.backup import RestoreError

    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    archive = zipfile.ZipFile(io.BytesIO(content))
    metadata = json.loads(archive.read("restaurar/metadatos.json"))
    metadata["rules"]["columns"].append("new_column")
    data = json.dumps(metadata).encode()
    manifest = json.loads(archive.read("manifest.json"))
    manifest["restore"]["sha256"]["restaurar/metadatos.json"] = hashlib.sha256(data).hexdigest()
    changed = _rewrite(
        content,
        {"restaurar/metadatos.json": data, "manifest.json": json.dumps(manifest).encode()},
    )
    with pytest.raises(RestoreError, match="restore_other_version"):
        container.backup.restore("acme-2", "ana", changed)


def test_a_backup_without_newer_tables_still_comes_back(
    container: Container, fixtures_dir: Path
) -> None:
    """A backup made before month decisions and profiles existed."""
    _applied(container, fixtures_dir)
    content = container.backup.build("acme", "ana")
    archive = zipfile.ZipFile(io.BytesIO(content))
    metadata = json.loads(archive.read("restaurar/metadatos.json"))
    del metadata["month_decisions"], metadata["company_profiles"]
    data = json.dumps(metadata).encode()
    manifest = json.loads(archive.read("manifest.json"))
    manifest["restore"]["sha256"]["restaurar/metadatos.json"] = hashlib.sha256(data).hexdigest()
    older = _rewrite(
        content,
        {"restaurar/metadatos.json": data, "manifest.json": json.dumps(manifest).encode()},
    )
    fresh = Container(Settings(data_dir=container.settings.data_dir / "otra"))
    fresh.backup.restore("acme", "ana", older)
    assert fresh.gold.status("acme").current is not None


def test_a_huge_backup_is_refused(tmp_path: Path) -> None:
    from dataguia.storage.backup import RestoreError

    container = Container(Settings(data_dir=tmp_path, max_company_mb=1))
    with pytest.raises(RestoreError, match="restore_too_large"):
        container.backup.restore("acme", "ana", b"x" * (2 * 1024 * 1024))
    # A small zip that unzips into far more than a company can hold.
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bomb:
        bomb.writestr(
            "manifest.json",
            json.dumps(
                {
                    "restore": {
                        "format": 1,
                        "sha256": {"restaurar/metadatos.json": ""},
                        "originals": {},
                    }
                }
            ),
        )
        bomb.writestr("restaurar/metadatos.json", b"0" * (5 * 1024 * 1024))
    with pytest.raises(RestoreError, match="restore_too_large"):
        container.backup.restore("acme", "ana", out.getvalue())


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
