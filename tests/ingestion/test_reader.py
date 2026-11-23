"""Reading real files into raw text tables."""

import io
import json
import zipfile
from pathlib import Path

import pytest

from dataguia.ingestion import (
    IngestionError,
    IngestionErrorCode,
    IngestionLimits,
    RawTable,
    read_file,
)

LIMITS = IngestionLimits()


def _read(fixtures_dir: Path, name: str) -> list[RawTable]:
    return read_file(name, (fixtures_dir / name).read_bytes(), LIMITS)


def _technical(table: RawTable) -> list[str]:
    return [column.technical for column in table.columns]


def _error(name: str, content: bytes, limits: IngestionLimits = LIMITS) -> IngestionErrorCode:
    with pytest.raises(IngestionError) as error:
        read_file(name, content, limits)
    return error.value.code


def _xlsx_like(workbook: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "x")
        archive.writestr("xl/workbook.xml", workbook)
    return buffer.getvalue()


def test_header_on_row_3(fixtures_dir: Path) -> None:
    (table,) = _read(fixtures_dir, "encabezado_fila_3.csv")
    assert table.header_row == 3
    assert _technical(table) == ["fecha", "producto", "cantidad", "precio"]
    assert table.rows[1] == ["16/03/2026", "Aceite", None, "4.25"]
    assert table.row_numbers == [4, 5, 6]


def test_repeated_columns(fixtures_dir: Path) -> None:
    (table,) = _read(fixtures_dir, "columnas_repetidas.csv")
    assert _technical(table) == [
        "codigo",
        "precio",
        "precio_2",
        "column_4",
        "descripcion_del_articulo",
    ]


def test_semicolon_latin1(fixtures_dir: Path) -> None:
    (table,) = _read(fixtures_dir, "punto_y_coma_latin1.csv")
    assert table.columns[0].original == "Compañía"
    assert table.rows[0] == ["Peñalosa", "6000-1234", "1.234,56"]


def test_every_non_empty_sheet_becomes_a_table(fixtures_dir: Path) -> None:
    tables = _read(fixtures_dir, "varias_hojas.xlsx")
    assert [t.sheet for t in tables] == ["Ventas", "Inventario 2026"]
    sales, stock = tables
    assert sales.rows[0] == ["2026-03-15", "0012", "2", "7.5", "TRUE"]
    assert sales.rows[1][0] == "2026-03-16 14:30:00"
    assert stock.header_row == 3
    assert stock.rows[1] == ["0013", None, "A-2"]


def test_json_keeps_leading_zeros_and_nested_values(fixtures_dir: Path) -> None:
    (table,) = _read(fixtures_dir, "clientes.json")
    assert _technical(table) == ["id", "nombre", "contacto_correo", "etiquetas"]
    assert table.rows[0] == ["001", "Ana", "ana@example.com", None]
    assert json.loads(table.rows[1][3] or "") == ["vip", "mayorista"]


def test_json_with_several_lists_gives_several_tables() -> None:
    content = b'{"ventas": [{"a": 1}], "clientes": [{"b": 1.50}], "version": 3}'
    tables = read_file("x.json", content, LIMITS)
    assert [t.sheet for t in tables] == ["ventas", "clientes"]
    assert tables[1].rows == [["1.50"]]


def test_json_without_records_is_rejected() -> None:
    assert _error("x.json", b"[1, 2, 3]") is IngestionErrorCode.NO_TABLES


def test_deeply_nested_json_is_rejected() -> None:
    content = b"[" * 100_000 + b"]" * 100_000
    assert _error("x.json", content) is IngestionErrorCode.CONTENT_MISMATCH


def test_whitespace_is_preserved_in_bronze() -> None:
    (table,) = read_file("x.csv", b"a,b\n PANAMA ,1\n", LIMITS)
    assert table.rows[0][0] == " PANAMA "


def test_rows_longer_than_the_header_keep_all_their_values() -> None:
    (table,) = read_file("x.csv", b"a,b\n1,2,3\n4,5\n", LIMITS)
    assert _technical(table) == ["a", "b", "column_3"]
    assert table.rows == [["1", "2", "3"], ["4", "5", None]]


def test_file_without_header_gets_generated_names() -> None:
    (table,) = read_file("x.csv", b"1,2\n3,4\n", LIMITS)
    assert table.header_row is None
    assert _technical(table) == ["column_1", "column_2"]
    assert len(table.rows) == 2


def test_header_without_rows_is_rejected() -> None:
    assert _error("x.csv", b"a,b,c\n") is IngestionErrorCode.NO_TABLES


def test_row_limit() -> None:
    content = b"a\n" + b"1\n" * 20
    assert _error("x.csv", content, IngestionLimits(max_rows=10)) is (
        IngestionErrorCode.TOO_MANY_ROWS
    )


def test_column_limit() -> None:
    assert _error("x.csv", b"a,b,c\n1,2,3\n", IngestionLimits(max_columns=2)) is (
        IngestionErrorCode.TOO_MANY_COLUMNS
    )


def test_zip_bomb_is_rejected_before_reading() -> None:
    limits = IngestionLimits(max_uncompressed_mb=1)
    assert _error("x.xlsx", _xlsx_like("0" * 3_000_000), limits) is (
        IngestionErrorCode.TOO_LARGE_UNCOMPRESSED
    )


def test_corrupt_excel_is_rejected_with_a_clear_code() -> None:
    assert _error("x.xlsx", _xlsx_like("not xml")) is IngestionErrorCode.UNREADABLE
