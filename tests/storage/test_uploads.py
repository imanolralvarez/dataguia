"""Bronze layer: files are stored untouched and become DuckDB tables."""

from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.ingestion import IngestionError, IngestionErrorCode
from dataguia.settings import Settings


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def test_upload_creates_a_bronze_table_with_its_origin(
    container: Container, fixtures_dir: Path
) -> None:
    content = (fixtures_dir / "encabezado_fila_3.csv").read_bytes()
    result = container.uploads.load("acme", "ana", "Ventas Marzo.csv", content)
    (table,) = result.tables
    assert table.name == "ventas_marzo"
    assert (table.row_count, table.header_row, table.sheet) == (3, 3, None)
    assert [c.original for c in table.columns] == ["Fecha", "Producto", "Cantidad", "Precio"]
    data = container.uploads.read_rows("acme", table.id)
    assert data.row_numbers == [4, 5, 6]
    assert data.columns["cantidad"] == ["2", None, "5"]


def test_the_original_file_is_kept_byte_by_byte(container: Container, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "punto_y_coma_latin1.csv").read_bytes()
    container.uploads.load("acme", "ana", "../../x.csv", content)
    (stored,) = (container.workspace("acme").root / "files").iterdir()
    assert stored.read_bytes() == content
    assert stored.suffix == ".csv"
    assert "x" not in stored.stem


def test_every_sheet_is_a_table(container: Container, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "varias_hojas.xlsx").read_bytes()
    result = container.uploads.load("acme", "ana", "datos.xlsx", content)
    assert [t.name for t in result.tables] == ["datos_ventas", "datos_inventario_2026"]


def test_uploading_twice_never_overwrites(container: Container) -> None:
    for expected in ("ventas", "ventas_2"):
        result = container.uploads.load("acme", "ana", "ventas.csv", b"a,b\nx,1\n")
        assert result.tables[0].name == expected
    assert len(container.uploads.list_tables("acme")) == 2


def test_name_without_ascii_letters(container: Container) -> None:
    result = container.uploads.load("acme", "ana", "日本.csv", b"a,b\nx,1\n")
    assert result.tables[0].name == "table"


def test_tables_of_another_company_are_not_visible(container: Container) -> None:
    table = container.uploads.load("uno", "ana", "v.csv", b"a,b\nx,1\n").tables[0]
    assert container.uploads.list_tables("dos") == []
    with pytest.raises(LookupError):
        container.uploads.read_rows("dos", table.id)


def test_every_upload_is_in_the_audit_log(container: Container) -> None:
    container.uploads.load("acme", "ana", "ventas.csv", b"a,b\nx,1\n")
    (entry,) = container.audit.list("acme")
    assert (entry.action, entry.user) == ("file_loaded", "ana")
    assert entry.sql is not None
    assert "bronze" in entry.sql
    assert entry.detail["rows"] == 1
    assert container.audit.list("otra") == []


def test_file_size_limit(tmp_path: Path) -> None:
    container = Container(Settings(data_dir=tmp_path, max_upload_mb=1))
    with pytest.raises(IngestionError) as error:
        container.uploads.load("acme", "ana", "v.csv", b"a" * (1024 * 1024 + 1))
    assert error.value.code is IngestionErrorCode.TOO_LARGE


def test_company_quota(tmp_path: Path) -> None:
    container = Container(Settings(data_dir=tmp_path, max_upload_mb=1, max_company_mb=1))
    content = b"a,b\n" + b"x,1\n" * 150_000
    container.uploads.load("acme", "ana", "v.csv", content)
    with pytest.raises(IngestionError) as error:
        container.uploads.load("acme", "ana", "v.csv", content)
    assert error.value.code is IngestionErrorCode.COMPANY_QUOTA


def test_a_rejected_file_leaves_nothing_behind(container: Container) -> None:
    with pytest.raises(IngestionError):
        container.uploads.load("acme", "ana", "v.csv", b"%PDF-1.7")
    assert list((container.workspace("acme").root / "files").iterdir()) == []
    assert container.uploads.list_tables("acme") == []


def test_a_failure_after_storing_the_file_leaves_nothing_behind(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(container.audit, "record", fail)
    with pytest.raises(RuntimeError):
        container.uploads.load("acme", "ana", "v.csv", b"a,b\nx,1\n")
    assert list((container.workspace("acme").root / "files").iterdir()) == []
    assert container.uploads.list_tables("acme") == []
    with container.workspace("acme").connect() as con:
        assert con.execute("SELECT count(*) FROM duckdb_tables()").fetchone() == (0,)
