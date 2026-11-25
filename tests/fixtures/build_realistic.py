"""A workbook like the ones small shops really have, invented from start to finish.

``uv run python tests/fixtures/build_realistic.py``
"""

import datetime as dt
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

HERE = Path(__file__).resolve().parent
PRODUCTS = [
    ("00123", "Arroz Primor 5 lb", 3.25),
    ("00124", "Aceite vegetal 1 L", 4.10),
    ("00207", "Azúcar blanca 2 lb", 1.35),
    ("00310", "Café molido 1 lb", 5.75),
    ("01002", "Leche evaporada", 1.05),
    ("01015", "Jabón de lavar", 0.95),
    ("01100", "Papel higiénico x4", 2.60),
    ("02001", "Atún en agua", 1.45),
]
CUSTOMERS = ["Fonda Doña Mary", "Mini Super Chen", "Kiosco El Paso", "Público general"]
MESSY_CUSTOMERS = ["FONDA DOÑA MARY", "fonda dona mary ", "Mini Súper Chen", "Kiosko El Paso"]
NOTES = [
    "Cliente pidió factura a nombre de la empresa y entrega el lunes en la tarde",
    "pago con yappy",
    "Llamar a 6612-3344 antes de entregar",
]
SELLERS = ["Rosa", "Luis", "ROSA"]


def _fill_sales(sheet: Worksheet, rng: random.Random) -> None:
    sheet.append(["ABARROTERÍA LA ESQUINA"])
    sheet.merge_cells("A1:J1")
    sheet.append(["Reporte de ventas - Enero a Marzo 2026"])
    sheet.append([])
    sheet.append(
        [
            "Fecha",
            "N° Factura",
            "Cód. Art.",
            "Descripción",
            "Cliente",
            "Vendedor",
            "Cant.",
            "Precio\nUnit.",
            "Total",
            "Observaciones",
        ]
    )
    number = 5001
    start = dt.date(2026, 1, 2)
    for month in range(3):
        month_total = 0.0
        for _ in range(60):
            day = start + dt.timedelta(days=month * 30 + rng.randrange(28))
            code, name, price = rng.choice(PRODUCTS)
            quantity = rng.choice([1, 1, 2, 2, 3, 6, 12])
            total: float | str = round(quantity * price, 2)
            month_total += quantity * price
            date: object = dt.datetime(day.year, day.month, day.day)
            roll = rng.random()
            if roll < 0.10:
                date = day.strftime("%d/%m/%Y")
            elif roll < 0.14:
                date = day.strftime("%d-%m-%y")
            if rng.random() < 0.08:
                total = f"B/. {total:,.2f}"
            shown: float | str = f"B/.{price:.2f}" if rng.random() < 0.06 else price
            customer = rng.choice(MESSY_CUSTOMERS if rng.random() < 0.2 else CUSTOMERS)
            note = rng.choice(NOTES) if rng.random() < 0.12 else None
            sheet.append(
                [
                    date,
                    f"F-{number}",
                    code,
                    name,
                    customer,
                    rng.choice(SELLERS),
                    quantity,
                    shown,
                    total,
                    note,
                ]
            )
            number += 1
        sheet.append([None, None, None, "SUBTOTAL", None, None, None, None, round(month_total, 2)])
        sheet.append([])
    # Typical mistakes: a return, a typo in the year, a wrong total, a copied row.
    sheet.append([dt.datetime(2026, 3, 28), "F-5181", "00123", "Arroz Primor 5 lb",
                  "Mini Super Chen", "Luis", -2, 3.25, -6.5, "devolución"])  # fmt: skip
    sheet.append([dt.datetime(2062, 3, 28), "F-5182", "00310", "Café molido 1 lb",
                  "Kiosco El Paso", "Rosa", 1, 5.75, 5.75, None])  # fmt: skip
    sheet.append([dt.datetime(2026, 3, 29), "F-5183", "01002", "Leche evaporada",
                  "Público general", "Rosa", 6, 1.05, 63.0, None])  # fmt: skip
    copied = [dt.datetime(2026, 3, 30), "F-5184", "02001", "Atún en agua",
              "Fonda Doña Mary", "Luis", 12, 1.45, 17.4, None]  # fmt: skip
    sheet.append(copied)
    sheet.append(copied)
    sheet.append(["TOTAL GENERAL", None, None, None, None, None, None, None, 2345.67])


def _fill_stock(sheet: Worksheet) -> None:
    sheet.append(["Inventario al 31/03/2026"])
    sheet.append([])
    sheet.append(["SKU", "Producto", "Existencia", "Costo", "Proveedor", "Tel. proveedor"])
    for i, (code, name, price) in enumerate(PRODUCTS):
        # Excel turned the codes into numbers, so the zeros are gone.
        stock = [40, 12, -3, 25, 60, 0, 18, 33][i]
        phone = f"6{i}00-12{i}4"
        sheet.append([int(code), name, stock, round(price * 0.7, 2), "Distribuidora Istmo", phone])


def main() -> None:
    """Write the workbook. The seed makes it always the same."""
    rng = random.Random(2026)  # noqa: S311
    book = Workbook()
    sales = book.active
    assert sales is not None
    sales.title = "Ventas"
    _fill_sales(sales, rng)
    _fill_stock(book.create_sheet("Inventario"))
    book.create_sheet("Hoja3")
    book.save(HERE / "abarroteria_realista.xlsx")


if __name__ == "__main__":
    main()
