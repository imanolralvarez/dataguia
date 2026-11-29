"""Two made-up businesses with the usual mistakes of real spreadsheets.

    uv run python ejemplos/crear_ejemplos.py ejemplos

Everything is invented. The mistakes are on purpose: titles above the header, dates
typed as text, total rows, a repeated row, a wrong total, a return, misspelled names,
codes that lost their zeros, negative stock and a year typed wrong.
"""

import datetime as dt
import random
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent)
OUT.mkdir(parents=True, exist_ok=True)


def write_sales(ws, title, subtitle, header, rows):
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([subtitle])
    ws.append([])
    ws.append(header)
    for cell in ws[4]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append(row)


# ---------------------------------------------------------------- hardware store


def hardware() -> None:
    rnd = random.Random(7)
    products = [
        ("00123", "Martillo 16 oz", 6.50, 3.90, "Herramientas"),
        ("00145", "Destornillador plano", 2.25, 1.10, "Herramientas"),
        ("00210", 'Clavos 2" (libra)', 1.80, 0.95, "Fijación"),
        ("00211", 'Tornillos 1" (caja)', 3.40, 1.70, "Fijación"),
        ("00305", "Pintura blanca galón", 18.90, 11.50, "Pintura"),
        ("00306", 'Brocha 3"', 2.75, 1.20, "Pintura"),
        ("00410", "Cinta métrica 5 m", 4.95, 2.40, "Medición"),
        ("00415", "Nivel de burbuja", 7.80, 4.10, "Medición"),
        ("00520", "Cemento 42.5 kg", 9.60, 7.80, "Construcción"),
        ("00521", "Arena (saco)", 3.20, 2.10, "Construcción"),
        ("00630", 'Tubo PVC 1/2"', 2.10, 1.05, "Plomería"),
        ("00631", "Llave de paso", 5.40, 2.90, "Plomería"),
    ]
    customers = [
        "Constructora Pérez",
        "Juan Rodríguez",
        "Taller Mecánico Díaz",
        "Cliente contado",
        "María González",
        "Inversiones Batista",
    ]
    sellers = ["Carlos", "Ana", "Pedro"]
    rows = []
    invoice = 3401
    day = dt.date(2026, 9, 1)
    while day <= dt.date(2026, 11, 27):
        for _ in range(rnd.randint(1, 3)):
            invoice += 1
            customer = rnd.choice(customers)
            seller = rnd.choice(sellers)
            for _ in range(rnd.randint(1, 3)):
                code, name, price, _, _ = rnd.choice(products)
                qty = (
                    rnd.choice([1, 1, 2, 3, 5, 10]) if "Clavos" not in name else rnd.randint(2, 15)
                )
                # Mistakes people make: dates typed as text, leading zeros lost, names with typos.
                date_value = day if rnd.random() < 0.7 else day.strftime("%d/%m/%Y")
                # Excel turned the codes of the sales file into numbers: the zeros are gone.
                shown_code = int(code)
                if customer == "Constructora Pérez" and rnd.random() < 0.3:
                    customer_shown = rnd.choice(
                        ["constructora perez", "Constructora  Pérez ", "Constructora Peres"]
                    )
                else:
                    customer_shown = customer
                rows.append(
                    [
                        date_value,
                        f"F-{invoice}",
                        shown_code,
                        name,
                        customer_shown,
                        seller,
                        qty,
                        price,
                        round(qty * price, 2),
                    ]
                )
        day += dt.timedelta(days=rnd.choice([1, 1, 2]))
    # A return, a duplicated row, a total typed wrong and a subtotal in the middle.
    rows.insert(
        60,
        [
            dt.date(2026, 10, 3),
            "NC-12",
            305,
            "Pintura blanca galón",
            "Juan Rodríguez",
            "Ana",
            -1,
            18.90,
            -18.90,
        ],
    )
    rows.insert(90, list(rows[89]))
    rows[120][8] = round(rows[120][6] * rows[120][7] * 10, 2)
    cut = next(i for i, r in enumerate(rows) if isinstance(r[0], dt.date) and r[0].month == 10)
    rows.insert(
        cut,
        ["", "", "", "TOTAL SEPTIEMBRE", "", "", "", "", round(sum(r[8] for r in rows[:cut]), 2)],
    )
    rows.append(
        ["", "", "", "TOTAL GENERAL", "", "", "", "", round(sum(r[8] for r in rows if r[1]), 2)]
    )

    wb = Workbook()
    ws = wb.active
    ws.title = "Ventas"
    write_sales(
        ws,
        "Ferretería El Tornillo",
        "Ventas de septiembre a noviembre 2026",
        [
            "Fecha",
            "N° Factura",
            "Código",
            "Artículo",
            "Cliente",
            "Vendedor",
            "Cantidad",
            "Precio",
            "Total",
        ],
        rows,
    )
    for row in ws.iter_rows(min_row=5):
        if isinstance(row[0].value, dt.date):
            row[0].number_format = "DD/MM/YYYY"
    inv = wb.create_sheet("Inventario")
    inv.append(["Código", "Descripción", "Existencia", "Costo unitario", "Categoría"])
    stock = [25, 40, 120, 300, 14, 22, 18, 9, 60, 45, 80, 11]
    for (code, name, _, cost, category), units in zip(products, stock, strict=True):
        inv.append([code, name, units, cost, category])
    inv.append(["00999", 'Llave inglesa 10"', -2, 6.30, "Herramientas"])
    wb.save(OUT / "ferreteria_el_tornillo.xlsx")


# ---------------------------------------------------------------- pharmacy


def pharmacy() -> None:
    rnd = random.Random(11)
    products = [
        ("FA-001", "Acetaminofén 500 mg x10", 2.40, 1.10),
        ("FA-002", "Ibuprofeno 400 mg x10", 3.10, 1.45),
        ("FA-003", "Loratadina 10 mg x10", 4.50, 1.90),
        ("FA-004", "Suero oral 500 ml", 1.95, 0.90),
        ("FA-005", "Vitamina C 1 g x10", 5.25, 2.30),
        ("FA-006", "Alcohol 70% 250 ml", 2.15, 0.95),
        ("FA-007", "Curitas x20", 1.60, 0.55),
        ("FA-008", "Protector solar FPS 50", 12.90, 6.80),
        ("FA-009", "Jarabe para la tos", 6.75, 3.20),
        ("FA-010", "Pañales talla M x30", 14.50, 9.90),
    ]
    cashiers = ["Rosa", "Luis", "rosa "]
    rows = []
    ticket = 10001
    day = dt.date(2026, 10, 1)
    while day <= dt.date(2026, 11, 28):
        for _ in range(rnd.randint(2, 4)):
            ticket += 1
            for _ in range(rnd.randint(1, 2)):
                code, name, price, _ = rnd.choice(products)
                qty = rnd.choice([1, 1, 1, 2, 3])
                # Some days the date was typed as text, year first: a classic mix.
                date_value = day.strftime("%Y-%m-%d") if rnd.random() < 0.25 else day
                rows.append(
                    [
                        date_value,
                        ticket,
                        code,
                        name,
                        qty,
                        f"B/. {price:.2f}",
                        round(qty * price, 2),
                        rnd.choice(cashiers),
                    ]
                )
        day += dt.timedelta(days=1)
    rows.insert(
        40,
        [
            dt.date(2026, 10, 9),
            ticket + 1,
            "FA-008",
            "Protector solar FPS 50",
            -1,
            "B/. 12.90",
            -12.90,
            "Luis",
        ],
    )
    rows.insert(
        75,
        [
            dt.date(2062, 11, 2),
            ticket + 2,
            "FA-001",
            "Acetaminofén 500 mg x10",
            1,
            "B/. 2.40",
            2.40,
            "Rosa",
        ],
    )
    wb = Workbook()
    ws = wb.active
    ws.title = "Ventas"
    write_sales(
        ws,
        "Farmacia San José",
        "Movimientos de caja, octubre y noviembre 2026",
        ["Fecha venta", "Ticket", "SKU", "Producto", "Cant.", "P. Unit", "Importe", "Cajera"],
        rows,
    )
    for row in ws.iter_rows(min_row=5):
        if isinstance(row[0].value, dt.date):
            row[0].number_format = "DD/MM/YYYY"
    inv = wb.create_sheet("Stock")
    inv.append(["SKU", "Producto", "Stock", "Costo", "Proveedor"])
    stock = [140, 85, 60, 48, 33, 70, 120, 15, 26, 18]
    suppliers = [
        "Distribuidora Médica",
        "Farmacéutica Istmo",
        "Distribuidora Médica",
        "Farmacéutica Istmo",
        "Nutri Panamá",
        "Distribuidora Médica",
        "Distribuidora Médica",
        "Dermo Plus",
        "Farmacéutica Istmo",
        "Bebé Feliz",
    ]
    for (code, name, _, cost), units, supplier in zip(products, stock, suppliers, strict=True):
        inv.append([code, name, units, cost, supplier])
    wb.save(OUT / "farmacia_san_jose.xlsx")


hardware()
pharmacy()
print("ok", sorted(p.name for p in OUT.iterdir()))
