"""The catalog of metrics: each one is defined here and nowhere else."""

from collections.abc import Collection
from dataclasses import dataclass

from sqlglot import exp

from dataguia.modeling.star import DIALECT, gold


@dataclass(frozen=True)
class Metric:
    """A metric and what it needs to exist."""

    id: str
    table: str
    formula: str
    columns: tuple[str, ...]
    join_product: bool = False
    where: str | None = None
    coverage: str | None = None

    def is_available(self, existing: Collection[str]) -> bool:
        """Whether the model has every column it needs."""
        return all(column in existing for column in self.columns)

    def sql(self, formula: str | None = None, month: str | None = None) -> str:
        """Query that calculates it, for every row or for one month ('2026-02')."""
        query = exp.select(formula or self.formula, dialect=DIALECT).from_(
            gold(self.table).as_("f")
        )
        if month is not None:
            label = exp.func("strftime", exp.column("date", table="f"), exp.Literal.string("%Y-%m"))
            query = query.where(label.eq(exp.Literal.string(month)))
        if self.join_product:
            query = query.join(
                gold("dim_product").as_("p"), on="f.product_key = p.product_key", dialect=DIALECT
            )
        if self.where and formula is None:
            query = query.where(self.where, dialect=DIALECT)
        return query.sql(DIALECT)


MONTHLY = ("net_sales", "invoices", "units", "average_ticket")
"""Metrics the report compares month against month."""

METRICS: tuple[Metric, ...] = (
    Metric("net_sales", "fact_sales", "ROUND(SUM(total), 2)", ("fact_sales.total",)),
    Metric(
        "returns",
        "fact_sales",
        "ROUND(COALESCE(SUM(CASE WHEN is_return THEN total END), 0), 2)",
        ("fact_sales.total", "fact_sales.is_return"),
    ),
    Metric("units", "fact_sales", "SUM(quantity)", ("fact_sales.quantity",)),
    Metric("tips", "fact_sales", "ROUND(SUM(tip), 2)", ("fact_sales.tip",)),
    Metric("invoices", "fact_sales", "COUNT(DISTINCT invoice)", ("fact_sales.invoice",)),
    Metric(
        "average_ticket",
        "fact_sales",
        "ROUND(CAST(SUM(total) AS DECIMAL(18, 4)) / NULLIF(COUNT(DISTINCT invoice), 0), 2)",
        ("fact_sales.total", "fact_sales.invoice"),
    ),
    Metric(
        "gross_margin",
        "fact_sales",
        "ROUND(SUM(f.total - f.quantity * p.cost), 2)",
        (
            "fact_sales.total",
            "fact_sales.quantity",
            "fact_sales.product_key",
            "dim_product.cost",
        ),
        join_product=True,
        where="p.cost IS NOT NULL",
        coverage=(
            "ROUND(SUM(CASE WHEN p.cost IS NOT NULL THEN f.total END) / NULLIF(SUM(f.total), 0), 2)"
        ),
    ),
    Metric("stock_units", "fact_stock", "SUM(stock)", ("fact_stock.stock",)),
    Metric("expenses", "fact_expenses", "ROUND(SUM(amount), 2)", ("fact_expenses.amount",)),
)
