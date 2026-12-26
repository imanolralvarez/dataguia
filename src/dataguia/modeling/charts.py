"""The catalog of charts: each one is defined here, with fixed SQL, like the metrics.

Charts are calculated when the model is published and saved with it, so the screen
only draws them. Their texts are ``charts.<id>``.
"""

import datetime as dt
from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from dataguia.modeling.star import DIALECT, gold

ChartKind = Literal["line", "bar"]
MAX_BARS = 10
MAX_MONTHS = 24


@dataclass(frozen=True)
class Chart:
    """A chart: one label and one number per row."""

    id: str
    kind: ChartKind
    money: bool
    columns: tuple[str, ...]
    query: str
    """SQL with {fact}, {dim} or {table_name} placeholders for the gold tables."""
    dimension: str | None = None
    limit: int = MAX_BARS
    left_out_query: str | None = None
    """How much the chart leaves out on purpose, so the screen can say it."""
    last_day_query: str | None = None
    """The last day with data, for charts by month."""

    def is_available(self, existing: Collection[str]) -> bool:
        """Whether the model has every column it needs."""
        return all(column in existing for column in self.columns)

    def _names(self) -> dict[str, str]:
        # Every table it uses can be named too, as {fact_sales} or {dim_product}.
        tables = {column.split(".")[0] for column in self.columns}
        names = {table: gold(table).sql(DIALECT) for table in tables}
        names["fact"] = names[self.columns[0].split(".")[0]]
        if self.dimension:
            names["dim"] = gold(self.dimension).sql(DIALECT)
        if "fact_sales" in names:
            names["recent"] = RECENT.format(**names)
        return names

    def sql(self) -> str:
        """Query that calculates it."""
        return self.query.format(**self._names(), limit=self.limit)

    def last_day_sql(self) -> str | None:
        """Query for the last day with data, if the chart has one."""
        return self.last_day_query.format(**self._names()) if self.last_day_query else None

    def left_out_sql(self) -> str | None:
        """Query for what it leaves out, if it leaves something out."""
        if self.left_out_query is None:
            return None
        return self.left_out_query.format(**self._names())


class ChartData(BaseModel):
    """A chart ready to draw."""

    id: str
    kind: ChartKind
    money: bool
    labels: list[str]
    values: list[float]
    sql: str
    left_out: float | None = None
    """Amount left out on purpose, such as sales dated in the future."""
    last_day: dt.date | None = None
    """Last day with data: tells whether the last month is finished."""


# The 30 days before the last sale that already happened: a year typed wrong (2062)
# must not move the window to the future.
RECENT = (
    "recent AS (SELECT product_key, SUM(quantity) AS units FROM {fact_sales} "
    "WHERE date <= (SELECT MAX(date) FROM {fact_sales} WHERE date <= current_date) "
    "AND date > (SELECT MAX(date) FROM {fact_sales} WHERE date <= current_date) - 30 "
    "AND quantity > 0 AND product_key IS NOT NULL GROUP BY 1)"
)


CHARTS: tuple[Chart, ...] = (
    Chart(
        "sales_by_month",
        "line",
        money=True,
        columns=("fact_sales.date", "fact_sales.total"),
        # The last months, oldest first. A date in the future is a typing mistake, such
        # as 2062 for 2026: it would stretch the chart decades, so it is left out and said.
        query=(
            "SELECT label, value FROM ("
            "SELECT strftime(date, '%Y-%m') AS label, ROUND(SUM(total), 2) AS value "
            "FROM {fact} WHERE date IS NOT NULL AND date <= current_date "
            "GROUP BY 1 ORDER BY 1 DESC LIMIT {limit}"
            ") ORDER BY label"
        ),
        limit=MAX_MONTHS,
        left_out_query="SELECT ROUND(SUM(total), 2) FROM {fact} WHERE date > current_date",
        last_day_query="SELECT MAX(date) FROM {fact} WHERE date <= current_date",
    ),
    Chart(
        "top_products",
        "bar",
        money=True,
        columns=("fact_sales.product_key", "fact_sales.total", "dim_product.name"),
        query=(
            "SELECT COALESCE(d.name, f.product_key) AS label, ROUND(SUM(f.total), 2) AS value "
            "FROM {fact} AS f LEFT JOIN {dim} AS d ON f.product_key = d.product_key "
            "GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {limit}"
        ),
        dimension="dim_product",
    ),
    Chart(
        "stock_by_product",
        "bar",
        money=False,
        columns=("fact_stock.product_key", "fact_stock.stock", "dim_product.name"),
        query=(
            "SELECT COALESCE(d.name, f.product_key) AS label, SUM(f.stock) AS value "
            "FROM {fact} AS f LEFT JOIN {dim} AS d ON f.product_key = d.product_key "
            "GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {limit}"
        ),
        dimension="dim_product",
    ),
    Chart(
        "sales_by_seller",
        "bar",
        money=True,
        columns=("fact_sales.seller_key", "fact_sales.total", "dim_seller.name"),
        query=(
            "SELECT COALESCE(d.name, f.seller_key) AS label, ROUND(SUM(f.total), 2) AS value "
            "FROM {fact} AS f LEFT JOIN {dim} AS d ON f.seller_key = d.seller_key "
            "GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {limit}"
        ),
        dimension="dim_seller",
    ),
    Chart(
        "days_of_stock",
        "bar",
        money=False,
        columns=(
            "fact_stock.stock",
            "fact_sales.quantity",
            "fact_sales.date",
            "fact_sales.product_key",
            "dim_product.name",
        ),
        # Products that run out first, at the pace they sold in the last 30 days.
        query=(
            "WITH {recent}, "
            "stock AS (SELECT product_key, SUM(stock) AS units FROM {fact_stock} "
            "WHERE stock IS NOT NULL GROUP BY 1) "
            "SELECT COALESCE(d.name, s.product_key) AS label, "
            "ROUND(GREATEST(s.units, 0) / (r.units / 30.0), 1) AS value "
            "FROM stock AS s JOIN recent AS r ON s.product_key = r.product_key "
            "LEFT JOIN {dim_product} AS d ON d.product_key = s.product_key "
            "ORDER BY 2, 1 LIMIT {limit}"
        ),
    ),
    Chart(
        "idle_stock",
        "bar",
        money=True,
        columns=(
            "fact_stock.stock",
            "fact_sales.quantity",
            "fact_sales.date",
            "fact_sales.product_key",
            "dim_product.cost",
        ),
        # Stock at cost of products nobody bought in the last 30 days: money sitting still.
        query=(
            "WITH {recent} "
            "SELECT COALESCE(d.name, s.product_key) AS label, "
            "ROUND(SUM(s.stock * d.cost), 2) AS value "
            "FROM {fact_stock} AS s JOIN {dim_product} AS d ON d.product_key = s.product_key "
            "WHERE s.stock > 0 AND d.cost IS NOT NULL "
            "AND s.product_key NOT IN (SELECT product_key FROM recent) "
            "GROUP BY 1 HAVING SUM(s.stock * d.cost) > 0 ORDER BY 2 DESC, 1 LIMIT {limit}"
        ),
    ),
)
