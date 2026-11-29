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

    def is_available(self, existing: Collection[str]) -> bool:
        """Whether the model has every column it needs."""
        return all(column in existing for column in self.columns)

    def sql(self) -> str:
        """Query that calculates it."""
        fact = self.columns[0].split(".")[0]
        names = {"fact": gold(fact).sql(DIALECT)}
        if self.dimension:
            names["dim"] = gold(self.dimension).sql(DIALECT)
        return self.query.format(**names, limit=self.limit)


class ChartData(BaseModel):
    """A chart ready to draw."""

    id: str
    kind: ChartKind
    money: bool
    labels: list[str]
    values: list[float]
    sql: str


CHARTS: tuple[Chart, ...] = (
    Chart(
        "sales_by_month",
        "line",
        money=True,
        columns=("fact_sales.date", "fact_sales.total"),
        # The last months, oldest first.
        query=(
            "SELECT label, value FROM ("
            "SELECT strftime(date, '%Y-%m') AS label, ROUND(SUM(total), 2) AS value "
            "FROM {fact} WHERE date IS NOT NULL GROUP BY 1 ORDER BY 1 DESC LIMIT {limit}"
            ") ORDER BY label"
        ),
        limit=MAX_MONTHS,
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
)
