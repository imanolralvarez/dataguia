"""What to order and how much, and which products make the money (ABC).

Fixed SQL reads the gold tables, like the charts; the rules below are plain Python, so
the same data always gives the same order. No AI is involved.

- ABC: products sorted by sales. Those that make the first 80 % of the money are A,
  the next 15 % B and the rest C. A products must never run out.
- Order: at the pace of the last 30 days, a product that won't last ``days`` gets
  enough units to last that long. Most urgent first: what already ran out (sales lost
  today), then A before B before C, then the ones that run out sooner.
"""

import math
from collections.abc import Collection, Sequence

from dataguia.modeling.charts import MAX_BARS, RECENT
from dataguia.modeling.gold_models import AbcClass, AbcSummary, OrderLine
from dataguia.modeling.star import DIALECT, UNKNOWN, gold

A_SHARE = 0.80
B_SHARE = 0.95
RECENT_DAYS = 30
MAX_ORDER_LINES = 30

ABC_COLUMNS = ("fact_sales.product_key", "fact_sales.total", "dim_product.name")
ORDER_COLUMNS = (
    "fact_stock.product_key",
    "fact_stock.stock",
    "fact_sales.product_key",
    "fact_sales.quantity",
    "fact_sales.date",
    "dim_product.name",
)


# Fixed SQL, like the charts: only the gold table names are filled in.
_ABC_QUERY = (
    "WITH revenue AS (SELECT product_key, SUM(total) AS amount FROM {fact_sales} "
    "WHERE product_key IS NOT NULL AND product_key <> '{unknown}' AND total > 0 GROUP BY 1) "
    "SELECT r.product_key, COALESCE(d.name, r.product_key) AS name, r.amount, "
    "COALESCE(SUM(r.amount) OVER (ORDER BY r.amount DESC, r.product_key "
    "ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) / SUM(r.amount) OVER () "
    "FROM revenue AS r LEFT JOIN {dim_product} AS d ON d.product_key = r.product_key "
    "ORDER BY r.amount DESC, r.product_key"
)
_ORDER_QUERY = (
    "WITH {recent}, "
    "stock AS (SELECT product_key, SUM(stock) AS units FROM {fact_stock} "
    "WHERE stock IS NOT NULL GROUP BY 1) "
    "SELECT s.product_key, COALESCE(d.name, s.product_key), s.units, r.units, {cost} "
    "FROM stock AS s JOIN recent AS r ON s.product_key = r.product_key "
    "LEFT JOIN {dim_product} AS d ON d.product_key = s.product_key"
)


def _names() -> dict[str, str]:
    names = {t: gold(t).sql(DIALECT) for t in ("fact_sales", "fact_stock", "dim_product")}
    names["recent"] = RECENT.format(**names)
    return names


def abc_sql(existing: Collection[str]) -> str | None:
    """Sales by product, best first: key, name, amount and the share of the products before it."""
    if not all(column in existing for column in ABC_COLUMNS):
        return None
    return _ABC_QUERY.format(**_names(), unknown=UNKNOWN)


def classify(rows: Sequence[Sequence[object]]) -> tuple[dict[str, AbcClass], AbcSummary | None]:
    """Each product's class, from the rows of :func:`abc_sql`, and the summary."""
    classes: dict[str, AbcClass] = {}
    a_names: list[str] = []
    a_amount = total = 0.0
    for key, name, amount, before in rows:
        share_before = float(str(before))
        money = float(str(amount))
        total += money
        if share_before < A_SHARE:
            classes[str(key)] = "A"
            a_amount += money
            a_names.append(str(name))
        else:
            classes[str(key)] = "B" if share_before < B_SHARE else "C"
    if not classes or total <= 0:
        return classes, None
    summary = AbcSummary(
        products=len(classes),
        a_products=len(a_names),
        a_share=round(a_amount / total, 4),
        a_names=a_names[:MAX_BARS],
    )
    return classes, summary


def order_sql(existing: Collection[str]) -> str | None:
    """Stock and units sold in the last 30 days of each product that sells: key, name,
    stock, sold and unit cost (NULL when there is none)."""
    if not all(column in existing for column in ORDER_COLUMNS):
        return None
    cost = "d.cost" if "dim_product.cost" in existing else "NULL"
    return _ORDER_QUERY.format(**_names(), cost=cost)


def order_lines(
    rows: Sequence[Sequence[object]], classes: dict[str, AbcClass], days: int
) -> list[OrderLine]:
    """Products that won't last ``days`` at their recent pace, with what to order."""
    lines: list[OrderLine] = []
    for key, name, stock, sold, unit_cost in rows:
        units_sold = float(str(sold))
        if units_sold <= 0:
            continue
        on_hand = max(float(str(stock)), 0.0)
        per_day = units_sold / RECENT_DAYS
        need = math.ceil(per_day * days - on_hand)
        if need <= 0:
            continue
        cost = None if unit_cost is None else round(float(str(unit_cost)) * need, 2)
        lines.append(
            OrderLine(
                product=str(name),
                # A product that sells but has no positive sales total is the least important.
                abc=classes.get(str(key), "C"),
                stock=on_hand,
                sold=units_sold,
                days_left=round(on_hand / per_day, 1),
                units=need,
                cost=cost,
            )
        )
    lines.sort(key=lambda line: (line.stock > 0, line.abc, line.days_left, line.product))
    return lines[:MAX_ORDER_LINES]
