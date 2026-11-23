"""Header row detection."""

import pytest

from dataguia.ingestion.header import detect_header_row

Grid = list[list[str | None]]


@pytest.mark.parametrize(
    ("grid", "expected"),
    [
        pytest.param([["Fecha", "Total"], ["15/03/2026", "3"]], 0, id="first-row"),
        pytest.param(
            [
                ["Reporte de ventas", None, None],
                [None, None, None],
                ["Fecha", "Producto", "Total"],
                ["15/03/2026", "Arroz", "3"],
            ],
            2,
            id="after-title-and-blank",
        ),
        pytest.param(
            [
                ["Sucursal:", "David", None, None, None],
                ["Fecha", "Producto", "Cantidad", "Precio", "Total"],
                ["15/03/2026", "Arroz", "2", "3.5", "7"],
                ["16/03/2026", "Aceite", "1", "4", "4"],
            ],
            1,
            id="metadata-is-not-header",
        ),
        pytest.param(
            [["1", "2.5", "15/03/2026"], ["2", "3.5", "16/03/2026"]], None, id="no-header"
        ),
        pytest.param(
            [["Producto", "2024", "2025", "2026"], ["Arroz", "10", "11", "12"]],
            0,
            id="years-as-names",
        ),
        pytest.param(
            [["Código", "Precio", "Precio", None, "Nombre"], ["A", "1", "2", "x", "y"]],
            0,
            id="empty-name",
        ),
        pytest.param([["Producto"], ["Arroz"], ["Aceite"]], 0, id="single-column"),
        pytest.param([[None, None]], None, id="empty-grid"),
    ],
)
def test_detect_header_row(grid: Grid, expected: int | None) -> None:
    assert detect_header_row(grid) == expected
