"""The catalog of charts: each one is defined here, with fixed SQL, like the metrics.

Charts are calculated when the model is published and saved with it, so the screen
only draws them. Their texts are ``charts.<id>``.
"""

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
    """SQL with {fact} and {dim} placeholders for the gold tables."""
    dimension: str | None = None
    limit: int = MAX_BARS
    left_out_query: str | None = None
    """How much the chart leaves out on purpose, so the screen can say it."""

    def is_available(self, existing: Collection[str]) -> bool:
        """Whether the model has every column it needs."""
        return all(column in existing for column in self.columns)

    def _names(self) -> dict[str, str]:
        fact = self.columns[0].split(".")[0]
        names = {"fact": gold(fact).sql(DIALECT)}
        if self.dimension:
            names["dim"] = gold(self.dimension).sql(DIALECT)
        return names

    def sql(self) -> str:
        """Query that calculates it."""
        return self.query.format(**self._names(), limit=self.limit)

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
)
