"""The queries of the chat, built as trees from a request. No text of the model goes in.

They name the gold tables without schema, as the SQL Guard wants: the service makes a
view for each one.
"""

import datetime as dt
from collections.abc import Collection, Sequence

from sqlglot import exp

from dataguia.agent.chat_models import Group, Measure
from dataguia.modeling.star import DIALECT, UNKNOWN

MAX_LINES = 10
MAX_PERIODS = 24
DIMENSIONS = {
    Group.PRODUCT: "product",
    Group.CUSTOMER: "customer",
    Group.SELLER: "seller",
    Group.BRANCH: "branch",
}
IN_TIME = frozenset({Group.MONTH, Group.WEEKDAY, Group.DAY})
"""Their labels have an order of their own."""

_MEASURES = {
    Measure.MONEY: ("ROUND(SUM(f.total), 2)", ("fact_sales.total",)),
    Measure.UNITS: ("SUM(f.quantity)", ("fact_sales.quantity",)),
    Measure.INVOICES: ("COUNT(DISTINCT f.invoice)", ("fact_sales.invoice",)),
    Measure.PROFIT: (
        "ROUND(SUM(CASE WHEN p.cost IS NOT NULL THEN f.total - f.quantity * p.cost END), 2)",
        ("fact_sales.total", "fact_sales.quantity", "fact_sales.product_key", "dim_product.cost"),
    ),
}
# The 1st of January of 2023 was a Sunday: 0 is Sunday and 6 Saturday.
_LABELS = {
    Group.CATEGORY: "p.category",
    Group.MONTH: "LEFT(CAST(f.date AS VARCHAR), 7)",
    Group.WEEKDAY: "DATE_DIFF('day', DATE '2023-01-01', f.date) % 7",
    Group.DAY: "CAST(f.date AS VARCHAR)",
}


def needed_columns(group: Group, measure: Measure) -> list[str]:
    """Columns the answer needs."""
    needed = list(_MEASURES[measure][1])
    if group in DIMENSIONS:
        needed.append(f"fact_sales.{DIMENSIONS[group]}_key")
    elif group is Group.CATEGORY:
        needed += ["fact_sales.product_key", "dim_product.category"]
    elif group in IN_TIME:
        needed.append("fact_sales.date")
    return needed


def _where(
    query: exp.Select, days: tuple[dt.date, dt.date] | None, products: Sequence[str] | None
) -> exp.Select:
    if days:
        first, last = (exp.cast(exp.Literal.string(day.isoformat()), "DATE") for day in days)
        query = query.where(exp.column("date", "f").between(first, last))
    if products is not None:
        keys = [exp.Literal.string(key) for key in products]
        query = query.where(exp.column("product_key", "f").isin(*keys))
    return query


def sales_sql(
    group: Group,
    measure: Measure,
    days: tuple[dt.date, dt.date] | None,
    products: Sequence[str] | None,
    existing: Collection[str],
    *,
    worst: bool = False,
    limit: int = MAX_LINES,
) -> str:
    """Sales, in total or split. Only for available columns (see ``needed_columns``)."""
    formula = _MEASURES[measure][0]
    if group is Group.WEEKDAY:
        # Some weekdays appear more times than others: the average of a day is fair.
        formula = f"ROUND(CAST({formula} AS DOUBLE) / COUNT(DISTINCT f.date), 2)"
    query = exp.select(dialect=DIALECT)
    joined = measure is Measure.PROFIT or group is Group.CATEGORY
    if group is not Group.NONE:
        label = _LABELS.get(group)
        if group in DIMENSIONS:
            name = DIMENSIONS[group]
            alias = "p" if group is Group.PRODUCT else "d"
            has_name = f"dim_{name}.name" in existing
            label = f"COALESCE({alias}.name, f.{name}_key)" if has_name else f"f.{name}_key"
            joined = joined or (has_name and alias == "p")
        query = query.select(f"{label} AS label", dialect=DIALECT)
    query = query.select(f"{formula} AS value", dialect=DIALECT).from_("fact_sales AS f")
    if joined:
        query = query.join("dim_product AS p", on="f.product_key = p.product_key", join_type="left")
    if group in DIMENSIONS and group is not Group.PRODUCT:
        name = DIMENSIONS[group]
        if f"dim_{name}.name" in existing:
            query = query.join(
                f"dim_{name} AS d", on=f"f.{name}_key = d.{name}_key", join_type="left"
            )
    query = _where(query, days, products)
    if group is not Group.NONE:
        query = query.where(f"{label} IS NOT NULL", dialect=DIALECT).group_by("1")
        if group in DIMENSIONS:
            query = query.where(f"f.{DIMENSIONS[group]}_key <> '{UNKNOWN}'", dialect=DIALECT)
        if group is Group.MONTH:
            query = query.order_by("1 DESC").limit(MAX_PERIODS)
        elif group is Group.WEEKDAY:
            query = query.order_by("1")
        else:
            query = query.order_by("2" if worst else "2 DESC", "1").limit(limit)
    return query.sql(DIALECT)


def stock_sql(products: Sequence[str] | None, existing: Collection[str]) -> str:
    """Units in stock by product, least first."""
    named = "dim_product.name" in existing
    label = "COALESCE(p.name, f.product_key)" if named else "f.product_key"
    query = exp.select(f"{label} AS label", "SUM(f.stock) AS value", dialect=DIALECT).from_(
        "fact_stock AS f"
    )
    if named:
        query = query.join("dim_product AS p", on="f.product_key = p.product_key", join_type="left")
    query = _where(query, None, products).where(f"{label} IS NOT NULL", dialect=DIALECT)
    return query.group_by("1").order_by("2", "1").sql(DIALECT)


def expenses_sql(days: tuple[dt.date, dt.date] | None, *, split: bool) -> str:
    """Expenses, in total or by kind."""
    query = exp.select(dialect=DIALECT)
    if split:
        query = query.select("f.expense AS label", dialect=DIALECT)
    query = query.select("ROUND(SUM(f.amount), 2) AS value", dialect=DIALECT)
    query = _where(query.from_("fact_expenses AS f"), days, None)
    if split:
        query = query.where("f.expense IS NOT NULL").group_by("1")
        query = query.order_by("2 DESC", "1").limit(MAX_LINES)
    return query.sql(DIALECT)


def days_sql(table: str) -> str:
    """First and last day with data. A date in the future is a typing mistake."""
    return (
        exp.select("MIN(f.date)", "MAX(f.date)")
        .from_(f"{table} AS f")
        .where("f.date <= CURRENT_DATE", dialect=DIALECT)
        .sql(DIALECT)
    )


def names_sql() -> str:
    """Every product and its name, to find the ones a question talks about."""
    return (
        exp.select("p.product_key", "p.name")
        .from_("dim_product AS p")
        .where("p.name IS NOT NULL", dialect=DIALECT)
        .sql(DIALECT)
    )
