"""Data structures of the gold layer."""

import datetime as dt
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from dataguia.advisor.models import Relation
from dataguia.modeling.charts import ChartData


class GoldConfig(BaseModel):
    """Thresholds of the gold layer. Set with ``DATAGUIA_GOLD__<NAME>``."""

    total_tolerance: float = Field(default=0.01, ge=0)
    fresh_days: int = Field(default=60, ge=1)
    oldest_year: int = 1990
    max_future_days: int = Field(default=1, ge=0)
    min_volume_ratio: float = Field(default=0.5, gt=0, le=1)
    max_calendar_days: int = Field(default=36_525, ge=1)
    order_days: int = Field(
        default=14, ge=1, description="An order should cover this many days of sales."
    )


ITBMS = 0.07
"""Panama's sales tax: most of what a shop sells pays this rate or none."""
MAX_ROUNDING = 1.0
"""A register rounds line by line: up to this much in a whole month is not a missing sale."""


class ModelNotReadyError(Exception):
    """Something blocks the model. The UI shows the problems of the status."""


class Problem(BaseModel):
    """Something missing or doubtful. Its text is ``model_problems.<code>``."""

    code: str
    blocking: bool
    table: str = ""
    column: str = ""


class RelationRequest(BaseModel):
    """The user confirms or rejects a connection."""

    left_table: str
    left_column: str
    right_table: str
    right_column: str
    accepted: bool


class RelationStatus(BaseModel):
    """A connection and what the user decided about it."""

    relation: Relation
    accepted: bool | None


def is_sure(item: RelationStatus) -> bool:
    """A connection nobody answered that matches so well it only needs the final approval."""
    return item.accepted is None and not item.relation.needs_question


class MonthRequest(BaseModel):
    """The user says whether a newer load replaces the days it shares, or adds to them."""

    newer_table: str
    older_table: str
    add: bool


class MonthOverlap(BaseModel):
    """Days that a newer load shares with an older one, and what the user decided.

    Until they answer (``add`` is None), the newer load replaces those days.
    """

    newer_table: str
    older_table: str
    first: dt.date
    last: dt.date
    add: bool | None


class ControlRequest(BaseModel):
    """What the client's own register says a month sold. Without a total, it is cleared."""

    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    total: float | None = Field(allow_inf_nan=False)


class ControlReason(StrEnum):
    """Where to look when a month doesn't match. Its text is ``control.reason.<value>``."""

    RETURNS = "returns"
    """The register didn't subtract them."""
    TAX = "tax"
    """The register's number includes the ITBMS."""
    TAX_IN_FILE = "tax_in_file"
    """The totals of the file include it."""
    DAYS = "days"
    """The file has no sales on days when the shop usually sells."""
    MISSING = "missing"
    EXTRA = "extra"


class ControlCheck(BaseModel):
    """The net sales of a month in the report, against what the client's register says."""

    month: str
    report: float
    control: float | None
    """``None`` until someone types it."""
    returns: float = 0
    """What was returned that month, below zero."""
    quiet_days: list[dt.date] = []

    @property
    def difference(self) -> float | None:
        """Below zero, the report is short of what the register says."""
        return None if self.control is None else round(self.report - self.control, 2)

    @property
    def matches(self) -> bool | None:
        """Whether both say the same. ``None`` if there is nothing to compare."""
        return None if self.control is None else self._near(self.report)

    @property
    def reason(self) -> ControlReason | None:
        """The likeliest cause of a difference, from fixed rules."""
        if self.control is None or self.matches:
            return None
        if self.returns and self._near(self.report - self.returns):
            return ControlReason.RETURNS
        if self._near(self.report * (1 + ITBMS)):
            return ControlReason.TAX
        if self._near(self.report / (1 + ITBMS)):
            return ControlReason.TAX_IN_FILE
        if self.report > self.control:
            return ControlReason.EXTRA
        return ControlReason.DAYS if self.quiet_days else ControlReason.MISSING

    def _near(self, value: float) -> bool:
        return self.control is not None and round(abs(value - self.control), 2) <= MAX_ROUNDING


class QualityResult(BaseModel):
    """Result of a quality test. Its text is ``quality_tests.<code>``."""

    code: str
    table: str
    column: str | None
    blocking: bool
    passed: bool
    failed_rows: int


class Source(BaseModel):
    """Where a gold column comes from."""

    file: str
    table: str
    column: str
    original: str | None


class DictionaryEntry(BaseModel):
    """A gold column and its origin. Its text is ``dictionary.<column>``."""

    table: str
    column: str
    type: str
    sources: list[Source]


class MetricValue(BaseModel):
    """A metric, defined only once. Its texts are ``metrics.<id>``."""

    id: str
    value: float | None
    sql: str
    columns: list[str]
    coverage: float | None = None
    """Share of the sales it could be calculated for, when it isn't all of them."""


AbcClass = Literal["A", "B", "C"]


class OrderLine(BaseModel):
    """A product to order before it runs out, and how much."""

    product: str
    abc: AbcClass
    stock: float
    sold: float
    """Units sold in the last 30 days."""
    days_left: float
    units: int
    """Units to order so the stock lasts ``GoldConfig.order_days``."""
    cost: float | None = None
    """What those units cost, when the products have a cost."""


class AbcSummary(BaseModel):
    """How concentrated the sales are: the few products that make most of the money."""

    products: int
    a_products: int
    a_share: float
    """Share of the sales that the A products make (0-1)."""
    a_names: list[str]
    """The A products, best seller first (at most ``MAX_BARS``)."""


class GoldBuildInfo(BaseModel):
    """Result of building the gold layer."""

    built_at: dt.datetime
    published: bool
    stock_date: dt.date | None
    tables: dict[str, int]
    """Table -> number of rows."""
    tests: list[QualityResult]
    metrics: list[MetricValue]
    dictionary: list[DictionaryEntry]
    charts: list[ChartData] = []
    """Older models were saved without charts."""
    by_month: dict[str, dict[str, float | None]] = {}
    """The last two months (or the only one) -> metric -> value: report and operator panel."""
    returns: dict[str, float] = {}
    """Those months -> what was returned, below zero."""
    quiet_days: list[dt.date] = []
    """Days of those months without a sale, when the shop usually sells."""
    orders: list[OrderLine] = []
    """What to order, most urgent first. Needs stock and sales by product."""
    abc: AbcSummary | None = None

    @property
    def lacks_months(self) -> bool:
        """Saved by 0.6.0 or before: it has the sales chart, but not the numbers of each month."""
        return not self.by_month and any(chart.id == "sales_by_month" for chart in self.charts)


class ModelStatus(BaseModel):
    """Everything the user sees about the model."""

    problems: list[Problem]
    relations: list[RelationStatus]
    has_stock: bool
    build: GoldBuildInfo | None
    """Last attempt to build, published or not."""
    current: GoldBuildInfo | None
    """The model that is published now."""
    outdated: bool
    """The data, the decisions or the app changed since the last apply."""
    months: dict[str, list[str]] = {}
    """Kind of fact -> the loads joined in it, oldest first. Only when there are two or more."""
    overlaps: list[MonthOverlap] = []
    control: ControlCheck | None = None
    """The last finished month against the client's register. ``None`` without months."""
