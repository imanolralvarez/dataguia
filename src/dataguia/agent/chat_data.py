"""What the chat reads: the days a question means, its products and the published numbers."""

import calendar
import datetime as dt

import duckdb
from sqlglot import exp

from dataguia.agent import chat_sql as sql
from dataguia.agent.chat_models import ChatRequest, Line, Period
from dataguia.modeling.charts import ChartData
from dataguia.modeling.gold_models import GoldBuildInfo
from dataguia.modeling.star import DIALECT, gold
from dataguia.profiling.values import normalize_text
from dataguia.sql_guard import SqlGuard, run_guarded

Days = tuple[dt.date, dt.date]
_DAY = dt.timedelta(days=1)
_SMALL = frozenset(
    {"de", "del", "la", "el", "los", "las", "un", "una", "y", "en", "the", "of", "a", "and"}
)

# ---------------------------------------------------------------- products


def _words(text: str) -> list[str]:
    plain = "".join(c if c.isalnum() else " " for c in normalize_text(text))
    return [word for word in plain.split() if word not in _SMALL]


def _stems(word: str) -> set[str]:
    """The word and its singular: 'panes' is 'pan', 'leches' is 'leche'."""
    found = {word}
    if len(word) > 3 and word.endswith("s"):
        found.add(word[:-1])
    if len(word) > 4 and word.endswith("es"):
        found.add(word[:-2])
    return found


def find_products(text: str, names: dict[str, str]) -> list[str]:
    """Keys of the products that have every word of the text. Whole words go first."""
    wanted = [_stems(word) for word in _words(text)]
    if not wanted:
        return []
    split = {key: _words(name) for key, name in names.items()}
    whole = [
        key
        for key, words in split.items()
        if all(any(stems & _stems(word) for word in words) for stems in wanted)
    ]
    return whole or [
        key
        for key, words in split.items()
        if all(any(word.startswith(tuple(stems)) for word in words) for stems in wanted)
    ]


# ---------------------------------------------------------------- days


def month_days(day: dt.date) -> Days:
    """First and last day of the month of a day."""
    last = calendar.monthrange(day.year, day.month)[1]
    return day.replace(day=1), day.replace(day=last)


def period_days(request: ChatRequest, known: Days, today: dt.date) -> Days | None:
    """The days a period means. ``None`` is every one, also the sales without a date.

    "The last 7 days" end in the last day with data: a file of last month has no sales of
    this week, and an empty answer would help nobody.
    """
    last = known[1]
    match request.period:
        case Period.TODAY:
            return today, today
        case Period.YESTERDAY:
            return today - _DAY, today - _DAY
        case Period.LAST_7_DAYS:
            return last - 6 * _DAY, last
        case Period.LAST_30_DAYS:
            return last - 29 * _DAY, last
        case Period.THIS_MONTH:
            return month_days(today)
        case Period.LAST_MONTH:
            return month_days(today.replace(day=1) - _DAY)
        case Period.ONE_MONTH if request.month:
            # The last time that month happened in the data: in March, "December" is last year's.
            year = last.year if request.month <= last.month else last.year - 1
            return month_days(dt.date(year, request.month, 1))
        case Period.THIS_YEAR:
            return dt.date(today.year, 1, 1), dt.date(today.year, 12, 31)
        case _:
            return None


def months_to_compare(known: Days, today: dt.date) -> tuple[Days, Days] | None:
    """The month before and the last one, or ``None`` if there is only one.

    While the last month is still going on, the same days of both are compared.
    """
    last = month_days(known[1])
    before = month_days(last[0] - _DAY)
    if known[0] > before[1]:
        return None
    if month_days(today) == last and known[1] < last[1]:
        same = min(known[1].day, before[1].day)
        return (before[0], before[0].replace(day=same)), (last[0], known[1])
    return before, last


# ---------------------------------------------------------------- numbers


class ChatData:
    """The published numbers of one company, for one question."""

    def __init__(
        self,
        con: duckdb.DuckDBPyConnection,
        build: GoldBuildInfo,
        guard: SqlGuard,
        timeout: float,
        today: dt.date,
    ) -> None:
        self._con = con
        self._guard = guard
        self._timeout = timeout
        self.build = build
        self.today = today
        self.ran: list[str] = []
        self.columns = {f"{entry.table}.{entry.column}" for entry in build.dictionary}
        if not any(metric.id == "gross_margin" for metric in build.metrics):
            self.columns.discard("dim_product.cost")  # It is there, but empty.
        for table in build.tables:
            # A view per table: the Guard only accepts plain names in a SELECT.
            con.execute(
                exp.Create(
                    this=exp.to_table(table, dialect=DIALECT),
                    kind="VIEW",
                    replace=True,
                    properties=exp.Properties(expressions=[exp.TemporaryProperty()]),
                    expression=exp.select("*").from_(gold(table)),
                ).sql(DIALECT)
            )

    def rows(self, query: str) -> list[tuple[object, ...]]:
        """Run a query that the SQL Guard accepts."""
        safe = self._guard.check_select(query, self.build.tables)
        self.ran.append(safe)
        return run_guarded(self._con, safe, self._timeout).rows

    def number(self, query: str) -> float:
        """The only value of a query, or zero when there is nothing to add up."""
        value = self.rows(query)[0][0]
        return 0.0 if value is None else float(str(value))

    def lines(self, query: str) -> list[Line]:
        """Label and value of each row."""
        return [
            Line(label=str(label), value=float(str(value)))
            for label, value in self.rows(query)
            if value is not None
        ]

    def days(self, table: str) -> Days | None:
        """First and last day with data."""
        if f"{table}.date" not in self.columns:
            return None
        first, last = self.rows(sql.days_sql(table))[0]
        if isinstance(first, dt.date) and isinstance(last, dt.date):
            return first, last
        return None

    def chart(self, chart_id: str) -> ChartData | None:
        """A chart that was calculated when the numbers were published."""
        return next((chart for chart in self.build.charts if chart.id == chart_id), None)

    def products(self, text: str) -> list[str]:
        """Keys of the products a text names."""
        if "dim_product.name" not in self.columns:
            return []
        return find_products(
            text, {str(key): str(name) for key, name in self.rows(sql.names_sql())}
        )
