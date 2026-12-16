"""Regenerate the cash-register exports: ``uv run python tests/fixtures/pos/build_pos.py``.

Invented shop, products and sales: no real person or business. The columns follow what
each system documents (see ``docs/decisions/0010-sistemas-de-caja.md``).
"""

import csv
import datetime as dt
import io
from dataclasses import dataclass
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).resolve().parent
STORE = "Minisúper La Brisa"


@dataclass(frozen=True)
class Product:
    code: str
    barcode: str
    name: str
    category: str
    price: float
    cost: float
    rate: float
    """ITBMS: basic food is exempt (0 %), the rest pays 7 %."""
    stock: int


PRODUCTS = (
    Product("10001", "7400000000011", "Arroz 5 lb", "Granos", 3.75, 2.90, 0.0, 40),
    Product("10002", "7400000000028", "Aceite 1 L", "Abarrotes", 4.25, 3.20, 0.0, 18),
    Product("10003", "7400000000035", "Leche entera 1 L", "Lácteos", 1.65, 1.20, 0.0, 30),
    Product("10004", "7400000000042", "Soda 2 L", "Bebidas", 2.10, 1.35, 0.07, 24),
    Product("10005", "7400000000059", "Galletas surtidas", "Snacks", 1.25, 0.80, 0.07, 3),
    Product("10006", "7400000000066", "Detergente 1 kg", "Limpieza", 3.40, 2.30, 0.07, 9),
    Product("10007", "7400000000073", "Huevos docena", "Frescos", 2.95, 2.20, 0.0, 12),
    Product("10008", "7400000000080", "Café molido 425 g", "Abarrotes", 5.50, 4.10, 0.0, 6),
)
BY_CODE = {p.code: p for p in PRODUCTS}

# (day of November 2026, hour, receipt lines: (code, quantity, discount in balboas)).
RECEIPTS = (
    (2, "07:41", (("10001", 2, 0.0), ("10003", 3, 0.0))),
    (3, "08:15", (("10004", 1, 0.0), ("10005", 4, 0.50))),
    (5, "12:02", (("10002", 1, 0.0), ("10007", 1, 0.0), ("10008", 1, 0.0))),
    (9, "17:30", (("10006", 2, 0.0), ("10004", 2, 0.20))),
    (13, "09:05", (("10001", 1, 0.0), ("10003", 2, 0.0), ("10005", 2, 0.0))),
    (16, "18:44", (("10008", 2, 1.00), ("10002", 1, 0.0))),
    (21, "10:10", (("10004", 3, 0.0), ("10007", 2, 0.0))),
    (27, "19:58", (("10001", 3, 0.0), ("10006", 1, 0.0), ("10003", 1, 0.0))),
)


@dataclass(frozen=True)
class Line:
    when: dt.datetime
    number: int
    product: Product
    quantity: int
    discount: float

    @property
    def gross(self) -> float:
        return round(self.quantity * self.product.price, 2)

    @property
    def net(self) -> float:
        return round(self.gross - self.discount, 2)

    @property
    def tax(self) -> float:
        return round(self.net * self.product.rate, 2)

    @property
    def total(self) -> float:
        return round(self.net + self.tax, 2)


def lines() -> list[Line]:
    found = []
    for number, (day, hour, items) in enumerate(RECEIPTS, start=1001):
        when = dt.datetime.combine(dt.date(2026, 11, day), dt.time.fromisoformat(hour))
        for code, quantity, discount in items:
            found.append(Line(when, number, BY_CODE[code], quantity, discount))
    return found


def _money(value: float) -> str:
    return f"{value:.2f}"


def _csv(name: str, rows: list[list[str]], delimiter: str = ",") -> None:
    buffer = io.StringIO()
    csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n").writerows(rows)
    (HERE / name).write_bytes(buffer.getvalue().encode("utf-8-sig"))


def build_loyverse_receipts() -> None:
    """Loyverse back office, Spanish: Recibos > Exportar > Recibos por artículo."""
    header = [
        "Fecha", "Número de recibo", "Tipo de recibo", "Categoría", "REF", "Artículo",
        "Variante", "Modificadores aplicados", "Cantidad", "Ventas brutas", "Descuentos",
        "Ventas netas", "Costo de los bienes", "Beneficio bruto", "Impuestos", "TPV",
        "Tienda", "Nombre del cajero", "Nombre del cliente", "Contactos del cliente",
        "Comentario", "Estado",
    ]  # fmt: skip
    cashiers = ("Cajera 1", "Cajero 2")
    rows = [header]
    for line in lines():
        cost = round(line.quantity * line.product.cost, 2)
        rows.append(
            [
                line.when.strftime("%d/%m/%Y %H:%M"),
                f"1-{line.number}",
                "Venta",
                line.product.category,
                line.product.code,
                line.product.name,
                "",
                "",
                str(line.quantity),
                _money(line.gross),
                _money(line.discount),
                _money(line.net),
                _money(cost),
                _money(line.net - cost),
                _money(line.tax),
                "TPV 1",
                STORE,
                cashiers[line.number % 2],
                "",
                "",
                "",
                "Cerrado",
            ]
        )
    _csv("loyverse_recibos_por_articulo.csv", rows)


def build_loyverse_items() -> None:
    """Loyverse back office: Artículos > Exportar. Its column names stay in English."""
    header = [
        "Handle", "SKU", "Name", "Category", "Description", "Sold by weight",
        "Option 1 name", "Option 1 value", "Cost", "Barcode", "Track stock",
        f"Available for sale [{STORE}]", f"Price [{STORE}]", f"In stock [{STORE}]",
        f"Low stock [{STORE}]", 'Tax - "ITBMS"',
    ]  # fmt: skip
    rows = [header]
    for p in PRODUCTS:
        handle = p.name.lower().replace(" ", "-")
        rows.append(
            [
                handle, p.code, p.name, p.category, "", "N", "", "", _money(p.cost),
                p.barcode, "Y", "Y", _money(p.price), str(p.stock), "5",
                "Y" if p.rate else "N",
            ]
        )  # fmt: skip
    _csv("loyverse_articulos.csv", rows)


def build_dgi_excel() -> None:
    """Free DGI biller (or a PAC portal): issued documents exported to Excel, one row per item."""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Documentos emitidos"
    sheet.append(["Facturación electrónica - Documentos emitidos"])
    sheet.append(["Período: 01/11/2026 al 30/11/2026"])
    sheet.append([])
    sheet.append(
        [
            "Fecha de emisión", "No. de factura", "CUFE", "Receptor", "Código", "Descripción",
            "Cantidad", "Precio unitario", "Descuento unitario", "Precio del ítem",
            "Tasa ITBMS", "ITBMS", "Total del ítem",
        ]
    )  # fmt: skip
    for line in lines():
        cufe = f"FE0120000000000-000-0000-0000000000{line.number}"
        sheet.append(
            [
                line.when.strftime("%d/%m/%Y"),
                f"{line.number:010d}",
                cufe,
                "Consumidor final",
                line.product.code,
                line.product.name,
                line.quantity,
                line.product.price,
                round(line.discount / line.quantity, 4),
                line.net,
                f"{line.product.rate:.0%}",
                line.tax,
                line.total,
            ]
        )
    total = [sum(getattr(line, part) for line in lines()) for part in ("net", "tax", "total")]
    sheet.append(["Total", *[None] * 8, *(round(value, 2) for value in total[:1]), None])
    sheet.cell(row=sheet.max_row, column=12, value=round(total[1], 2))
    sheet.cell(row=sheet.max_row, column=13, value=round(total[2], 2))
    book.save(HERE / "dgi_documentos_emitidos.xlsx")


def build_pac_tags() -> None:
    """A PAC's item report named with the DGI technical sheet's tags (``dPrItem``...)."""
    header = [
        "dFechaEm", "dNroDF", "dCodProd", "dDescProd", "dCantCodInt", "dPrUnit",
        "dPrUnitDesc", "dPrItem", "dTasaITBMS", "dValITBMS", "dValTotItem",
    ]  # fmt: skip
    rows = [header]
    for line in lines():
        rows.append(
            [
                line.when.strftime("%Y-%m-%dT%H:%M:%S-05:00"),
                f"{line.number:010d}",
                line.product.code,
                line.product.name,
                f"{line.quantity:.2f}",
                _money(line.product.price),
                f"{line.discount / line.quantity:.4f}",
                _money(line.net),
                "01" if line.product.rate else "00",
                _money(line.tax),
                _money(line.total),
            ]
        )
    _csv("pac_items_ficha_tecnica.csv", rows, delimiter=";")


if __name__ == "__main__":
    build_loyverse_receipts()
    build_loyverse_items()
    build_dgi_excel()
    build_pac_tags()
    every = lines()
    net, tax = (round(sum(getattr(line, part) for line in every), 2) for part in ("net", "tax"))
    print(f"lines={len(every)} net={net} tax={tax} units={sum(x.quantity for x in every)}")
