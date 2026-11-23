"""Regenerate the dirty sample files: ``uv run python tests/fixtures/build_fixtures.py``."""

import datetime as dt
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).resolve().parent


def _write_csv(name: str, lines: list[str], encoding: str = "utf-8", newline: str = "\n") -> None:
    (HERE / name).write_bytes((newline.join(lines) + newline).encode(encoding))


def build_header_row_3() -> None:
    """CSV with a title and a blank line before the header."""
    _write_csv(
        "encabezado_fila_3.csv",
        [
            "Reporte de ventas marzo 2026,,,",
            ",,,",
            "Fecha,Producto,Cantidad,Precio",
            "15/03/2026,Arroz 5 lb,2,3.50",
            "16/03/2026,Aceite,,4.25",
            "17/03/2026,Azúcar,5,1.10",
        ],
    )


def build_repeated_columns() -> None:
    """Repeated and empty column names, plus empty cells."""
    _write_csv(
        "columnas_repetidas.csv",
        [
            "Código,Precio ($),Precio ($),,Descripción del Artículo",
            "A001,1.00,1.20,x,Jabón",
            "A002,,2.40,,Cloro",
        ],
    )


def build_semicolon_latin1() -> None:
    """Semicolon separator and Windows encoding, as exported by Excel in Spanish."""
    _write_csv(
        "punto_y_coma_latin1.csv",
        ["Compañía;Teléfono;Monto", "Peñalosa;6000-1234;1.234,56", "José Ríos;6555-9876;789,00"],
        encoding="latin-1",
        newline="\r\n",
    )


def build_multi_sheet() -> None:
    """Excel with several sheets: one empty, one with the header on row 3."""
    book = Workbook()
    sales = book.active
    assert sales is not None
    sales.title = "Ventas"
    sales.append(["Fecha", "SKU", "Cantidad", "Total", "Pagado"])
    sales.append([dt.datetime(2026, 3, 15), "0012", 2, 7.5, True])
    sales.append([dt.datetime(2026, 3, 16, 14, 30), "0013", 1, 3, False])
    stock = book.create_sheet("Inventario 2026")
    stock.append(["Inventario de bodega"])
    stock.append([])
    stock.append(["SKU", "Existencias", "Ubicación"])
    stock.append(["0012", 40, "A-1"])
    stock.append(["0013", None, "A-2"])
    book.create_sheet("Vacía")
    book.save(HERE / "varias_hojas.xlsx")


def build_json() -> None:
    """JSON with nested values and rows that lack some keys."""
    (HERE / "clientes.json").write_bytes(

            b'[{"id": "001", "nombre": "Ana", "contacto": {"correo": "ana@example.com"}},\n'
            b' {"id": "002", "nombre": "Luis", "etiquetas": ["vip", "mayorista"]}]\n'

    )


def build_dirty_sales() -> None:
    """The main demo file: every validation of phase 1 finds something here."""
    rows = ["Factura,Fecha_venta,SKU,Cliente,Provincia,Teléfono,Cantidad,Precio,Total,Pagado"]
    provinces = ["Panamá", "panama", "PANAMA ", "Chiriquí", "Coclé", "Colón"]
    for i in range(1, 61):
        quantity = (i % 5) + 1
        price = 1.5 + (i % 7) * 0.75
        paid = "Sí" if i % 3 else "No"
        rows.append(
            f"F{i:04d},{(i % 28) + 1:02d}/03/2026,{i % 9:04d},Cliente {i % 12},"
            f"{provinces[i % len(provinces)]},6000{i:04d},{quantity},{price:.2f},"
            f"{quantity * price:.2f},{paid}"
        )
    rows.append("F0061,2026-03-15,0001,Cliente 3,Pnamá,60000061,2,12.50 $,25.00,si")
    rows.append("F0062,15-mar-26,0002,Cliente 4,Colón,60000062,1,N/A,0,No")
    rows.append("F0063,46096,0003,Cliente 5,Coclé,60000063,3,2.00,9.00,Sí")
    rows.append("F0064,31/02/2026,0004,Cliente 6,Atlántida,60000064,-2,2.00,-4.00,No")
    rows.append("F0065,15/03/2041,0005,Cliente 7,Panamá,60000065,1,9500.00,9500.00,Sí")
    rows += [rows[1], rows[2]]
    _write_csv("ventas_sucias.csv", rows)


if __name__ == "__main__":
    build_header_row_3()
    build_repeated_columns()
    build_semicolon_latin1()
    build_multi_sheet()
    build_json()
    build_dirty_sales()
