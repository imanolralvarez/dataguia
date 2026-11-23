"""Mechanics of the silver layer: copy, change, measure and publish.

Fixes run on a work table. The real silver table is replaced only at the end, so a
failure in the middle leaves everything as it was. Bronze is only read.
"""

from collections.abc import Sequence

import duckdb
from sqlglot import exp

from dataguia.modeling.decisions import CellChange, Impact
from dataguia.sql_guard import SqlGuard, run_guarded
from dataguia.storage.workspace import BRONZE, ROW_COLUMN, SILVER

# User tables never start with "_", so these names can't collide with them.
WORK = "_work"
BEFORE = "_before"
MAX_SAMPLES = 6


def _table(name: str, schema: str = SILVER) -> exp.Table:
    return exp.table_(name, db=schema, quoted=True)


def copy_sql(name: str, target: str) -> str:
    """SQL that copies a bronze table into the silver schema."""
    source = exp.select("*").from_(_table(name, BRONZE))
    create = exp.Create(this=_table(target), kind="TABLE", replace=True, expression=source)
    return create.sql("duckdb")


def _text_column(table: str, name: str) -> str:
    column = exp.column(name, table=table, quoted=True)
    return exp.cast(column, "VARCHAR", dialect="duckdb").sql("duckdb")


def _changed(before: str, after: str, column: str) -> str:
    """Condition that is true when a cell really changed.

    Converting "3.00" to the number 3.0 only changes how it is written. Losing the zeros
    of "0012" is different: that would be a real change.
    """
    number = exp.column(column, table="w", quoted=True).sql("duckdb")
    same_number = (
        f"TYPEOF({number}) IN ('DOUBLE', 'BIGINT', 'DECIMAL(18,4)') "
        f"AND TRY_CAST({before} AS DOUBLE) = TRY_CAST({after} AS DOUBLE) "
        f"AND NOT REGEXP_MATCHES({before}, '^[+-]?0[0-9]')"
    )
    return f"({before} IS DISTINCT FROM {after} AND NOT COALESCE({same_number}, FALSE))"


class SilverWork:
    """A work copy of a bronze table, inside an open connection."""

    def __init__(
        self,
        con: duckdb.DuckDBPyConnection,
        guard: SqlGuard,
        name: str,
        columns: Sequence[str],
        timeout_seconds: float,
    ) -> None:
        self._con = con
        self._guard = guard
        self._name = name
        self._columns = columns
        self._timeout = timeout_seconds
        self._run(copy_sql(name, WORK))

    def _run(self, sql: str) -> list[tuple[object, ...]]:
        return run_guarded(self._con, sql, self._timeout).rows

    def _drop(self, name: str) -> None:
        self._run(f"DROP TABLE IF EXISTS {_table(name).sql('duckdb')}")

    def apply(self, statements: Sequence[str]) -> None:
        """Run the statements of a fix. Each one passes through the Guard."""
        for statement in statements:
            self._run(self._guard.check_cleaning(statement, table=WORK, schema=SILVER))

    def apply_and_measure(self, statements: Sequence[str]) -> Impact:
        """Run a fix and report exactly what it changed."""
        self._snapshot(_table(WORK))
        try:
            self.apply(statements)
            return self._measure()
        finally:
            self._drop(BEFORE)

    def measure_total(self) -> Impact:
        """Compare the work table with bronze, so a row changed twice counts once."""
        self._snapshot(_table(self._name, BRONZE))
        try:
            return self._measure()
        finally:
            self._drop(BEFORE)

    def _snapshot(self, source: exp.Table) -> None:
        query = exp.select("*").from_(source)
        create = exp.Create(this=_table(BEFORE), kind="TABLE", replace=True, expression=query)
        self._run(create.sql("duckdb"))

    def _measure(self) -> Impact:
        row = exp.column(ROW_COLUMN, quoted=True).sql("duckdb")
        pairs = [(c, _text_column("b", c), _text_column("w", c)) for c in self._columns]
        joined = (
            exp.select()
            .from_(_table(BEFORE).as_("b"))
            .join(_table(WORK).as_("w"), on=f"b.{row} = w.{row}", dialect="duckdb")
        )
        changed = " OR ".join(_changed(b, w, c) for c, b, w in pairs)
        emptied = " + ".join(
            f"COUNT(CASE WHEN {b} IS NOT NULL AND {w} IS NULL THEN 1 END)" for _, b, w in pairs
        )
        ((changed_rows, emptied_cells, kept),) = self._run(
            joined.select(
                f"COUNT(CASE WHEN {changed} THEN 1 END)", emptied, "COUNT(*)", dialect="duckdb"
            ).sql("duckdb")
        )
        ((before,),) = self._run(exp.select("COUNT(*)").from_(_table(BEFORE)).sql("duckdb"))
        impact = Impact(
            changed_rows=int(str(changed_rows)),
            deleted_rows=int(str(before)) - int(str(kept)),
            emptied_cells=int(str(emptied_cells)),
        )
        # First the cells that become empty, because they are the ones worth checking.
        for only_emptied in (True, False):
            for column, b, w in pairs:
                missing = MAX_SAMPLES - len(impact.samples)
                if missing <= 0:
                    break
                condition = f"{w} IS NULL" if only_emptied else f"{w} IS NOT NULL"
                query = (
                    joined.select(f"b.{row}", b, w, dialect="duckdb")
                    .where(f"{_changed(b, w, column)} AND {condition}", dialect="duckdb")
                    .order_by(f"b.{row}", dialect="duckdb")
                    .limit(missing)
                )
                impact.samples += [
                    CellChange(
                        row=int(str(number)),
                        column=column,
                        before=None if old is None else str(old),
                        after=None if new is None else str(new),
                    )
                    for number, old, new in self._run(query.sql("duckdb"))
                ]
        return impact

    def read_as_text(self) -> tuple[list[int], dict[str, list[str | None]]]:
        """Read the work table as text, to diagnose it again."""
        row = exp.column(ROW_COLUMN, quoted=True).sql("duckdb")
        query = (
            exp.select(row, *(_text_column("w", c) for c in self._columns), dialect="duckdb")
            .from_(_table(WORK).as_("w"))
            .order_by(row, dialect="duckdb")
        )
        rows = self._run(query.sql("duckdb"))
        data: dict[str, list[str | None]] = {
            name: [None if r[i] is None else str(r[i]) for r in rows]
            for i, name in enumerate(self._columns, start=1)
        }
        return [int(str(r[0])) for r in rows], data

    def publish(self) -> None:
        """Replace the silver table with the work table, all at once."""
        new_name = exp.to_identifier(self._name, quoted=True).sql("duckdb")
        rename = f"ALTER TABLE {_table(WORK).sql('duckdb')} RENAME TO {new_name}"
        self._con.begin()
        try:
            self._drop(self._name)
            self._run(rename)
            self._con.commit()
        except BaseException:
            self._con.rollback()
            raise

    def discard(self) -> None:
        """Remove the work table if it is still there."""
        self._drop(WORK)
