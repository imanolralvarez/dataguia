"""Sanitized names for tables and columns."""

import pytest

from dataguia.ingestion.names import resolve_column_names, to_technical_name, unique_name


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        ("Fecha Venta", "fecha_venta"),
        ("Descripción del Artículo", "descripcion_del_articulo"),
        ("Precio ($)", "precio"),
        ("  % Descuento  ", "descuento"),
        ("Año", "ano"),
        ("2026", "c_2026"),
        ("_dg_row", "dg_row"),
        ('x"; DROP TABLE y; --', "x_drop_table_y"),
        ("../../etc/passwd", "etc_passwd"),
        ("日本", ""),
    ],
)
def test_technical_name(original: str, expected: str) -> None:
    assert to_technical_name(original) == expected


def test_technical_name_is_limited_in_length() -> None:
    assert len(to_technical_name("a" * 500)) <= 60


def test_repeated_and_empty_columns_are_resolved() -> None:
    columns = resolve_column_names(["Precio ($)", "precio", None, "  ", "Precio_2"])
    assert [c.technical for c in columns] == [
        "precio",
        "precio_2",
        "column_3",
        "column_4",
        "precio_2_2",
    ]
    assert [c.original for c in columns] == ["Precio ($)", "precio", None, None, "Precio_2"]


def test_resolved_names_are_always_unique() -> None:
    columns = resolve_column_names(["a_2", "a", "a", "a" * 70, "a" * 80])
    technical = [c.technical for c in columns]
    assert len(set(technical)) == len(technical)


def test_unique_name_adds_suffix_only_when_taken() -> None:
    assert unique_name("ventas", set()) == "ventas"
    assert unique_name("ventas", {"ventas", "ventas_2"}) == "ventas_3"
