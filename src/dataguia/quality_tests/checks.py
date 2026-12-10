"""Quality tests of the gold layer. The blocking ones stop the publication.

Each test is a query that counts the rows that fail: zero means it passed.
"""

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from sqlglot import exp

from dataguia.modeling.gold_models import GoldConfig, QualityResult
from dataguia.modeling.star import DIALECT, Entity, SourceTable, gold, name_key, quote, silver

Query = Callable[[str], int]


@dataclass(frozen=True)
class QualityTest:
    """A test and the query that counts its failures."""

    code: str
    table: str
    column: str | None
    blocking: bool
    sql: str


def _count(table: exp.Table, where: str) -> str:
    return exp.select("COUNT(*)").from_(table).where(where, dialect=DIALECT).sql(DIALECT)


class GoldTests:
    """Writes the tests of a model that is being built."""

    def __init__(self, config: GoldConfig, today: dt.date, prefix: str) -> None:
        self._config = config
        self._today = today
        self._prefix = prefix

    def _gold(self, name: str) -> exp.Table:
        return gold(name, self._prefix)

    def not_null(self, table: str, column: str, *, blocking: bool) -> QualityTest:
        """The column has no empty cells."""
        sql = _count(self._gold(table), f"{quote(column)} IS NULL")
        return QualityTest("not_null", table, column, blocking, sql)

    def unique(self, table: str, column: str) -> QualityTest:
        """No value is repeated."""
        counted = f"COUNT(*) - COUNT(DISTINCT {quote(column)})"
        sql = exp.select(counted, dialect=DIALECT).from_(self._gold(table)).sql(DIALECT)
        return QualityTest("unique", table, column, True, sql)

    def relationship(self, table: str, column: str, dimension: str, key: str) -> QualityTest:
        """Every value exists in the dimension."""
        keys = exp.select(quote(key), dialect=DIALECT).from_(self._gold(dimension))
        where = exp.and_(
            f"{quote(column)} IS NOT NULL",
            exp.column(column, quoted=True).isin(query=keys).not_(),
            dialect=DIALECT,
        )
        sql = exp.select("COUNT(*)").from_(self._gold(table)).where(where).sql(DIALECT)
        return QualityTest("relationship", table, column, True, sql)

    def same_rows(self, table: str, source: SourceTable) -> QualityTest:
        """The fact has exactly the rows of the clean table."""
        fact = exp.select("COUNT(*)").from_(self._gold(table)).subquery()
        clean = exp.select("COUNT(*)").from_(silver(source)).subquery()
        difference = exp.Abs(this=exp.Sub(this=fact, expression=clean))
        return QualityTest("same_rows", table, None, True, exp.select(difference).sql(DIALECT))

    def same_total(
        self,
        table: str,
        column: str,
        source: SourceTable,
        source_column: str,
        set_apart: str | None = None,
    ) -> QualityTest:
        """The sum is the same as in the clean table, adding back what was set apart."""

        def total(of: exp.Table | exp.Subquery, name: str, extra: str | None = None) -> exp.Expr:
            value = f"CAST({quote(name)} AS DOUBLE)"
            if extra:
                value = f"{value} + COALESCE(CAST({extra} AS DOUBLE), 0)"
            text = f"COALESCE(SUM({value}), 0)"
            return exp.select(text, dialect=DIALECT).from_(of).subquery()

        difference = exp.Abs(
            this=exp.Sub(
                this=total(self._gold(table), column, set_apart),
                expression=total(silver(source), source_column),
            )
        )
        limit = exp.Literal.number(str(self._config.total_tolerance))
        case = exp.Case(
            ifs=[
                exp.If(this=exp.GT(this=difference, expression=limit), true=exp.Literal.number(1))
            ],
            default=exp.Literal.number(0),
        )
        return QualityTest("same_total", table, column, True, exp.select(case).sql(DIALECT))

    def one_name(self, entity: Entity, source: SourceTable, name: str) -> QualityTest | None:
        """Each code has a single name in its table."""
        column = source.column(*entity.names)
        if not entity.by_code or column is None or entity.key_column(source) is None:
            return None
        key = entity.key(source)
        repeated = (
            exp.select(key, dialect=DIALECT)
            .from_(silver(source))
            .where(f"{key} <> '?'", dialect=DIALECT)
            .group_by(key, dialect=DIALECT)
            .having(f"COUNT(DISTINCT {name_key(column)}) > 1", dialect=DIALECT)
            .subquery("repeated")
        )
        sql = exp.select("COUNT(*)").from_(repeated).sql(DIALECT)
        return QualityTest("one_name", f"dim_{name}", "name", False, sql)

    def non_negative(self, table: str, column: str) -> QualityTest:
        """No value is below zero."""
        return QualityTest(
            "non_negative", table, column, False, _count(self._gold(table), f"{quote(column)} < 0")
        )

    def date_range(self, table: str, column: str) -> QualityTest:
        """Dates are neither in the future nor too old."""
        latest = self._today + dt.timedelta(days=self._config.max_future_days)
        oldest = dt.date(self._config.oldest_year, 1, 1)
        where = (
            f"{quote(column)} > CAST('{latest.isoformat()}' AS DATE) "
            f"OR {quote(column)} < CAST('{oldest.isoformat()}' AS DATE)"
        )
        return QualityTest("date_range", table, column, False, _count(self._gold(table), where))

    def fresh(self, table: str, column: str) -> QualityTest:
        """The most recent date is not too far away."""
        limit = self._today - dt.timedelta(days=self._config.fresh_days)
        is_old = f"MAX({quote(column)}) < CAST('{limit.isoformat()}' AS DATE)"
        case = f"CASE WHEN {is_old} THEN 1 ELSE 0 END"
        sql = exp.select(case, dialect=DIALECT).from_(self._gold(table)).sql(DIALECT)
        return QualityTest("fresh", table, column, False, sql)


def run_tests(tests: list[QualityTest], query: Query) -> list[QualityResult]:
    """Run every test, even after a failure, so the user sees everything at once."""
    results = []
    for test in tests:
        failed = query(test.sql)
        results.append(
            QualityResult(
                code=test.code,
                table=test.table,
                column=test.column,
                blocking=test.blocking,
                passed=failed == 0,
                failed_rows=failed,
            )
        )
    return results


def check_volume(
    rows: Mapping[str, int], previous: Mapping[str, int], config: GoldConfig
) -> list[QualityResult]:
    """Warn when a fact has far fewer rows than the last time."""
    return [
        QualityResult(
            code="volume",
            table=table,
            column=None,
            blocking=False,
            passed=rows[table] >= before * config.min_volume_ratio,
            failed_rows=max(0, before - rows[table]),
        )
        for table, before in previous.items()
        if table.startswith("fact_") and table in rows
    ]
