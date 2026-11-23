"""Helpers to validate small tables and to run the proposed SQL for real."""

import datetime as dt
from typing import Any

import duckdb
import polars as pl

from dataguia.ingestion.models import ColumnName
from dataguia.storage.workspace import ROW_COLUMN
from dataguia.validation import Finding, FindingCode, TableReport, ValidationConfig, validate_table
from dataguia.validation.fixes import TARGET

TODAY = dt.date(2026, 11, 23)
Data = dict[str, list[str | None]]


def validate(data: Data, **config: Any) -> TableReport:
    """Validate a table given as columns. Rows are numbered from 2, like in a CSV."""
    rows = len(next(iter(data.values())))
    return validate_table(
        columns=[ColumnName(original=name, technical=name) for name in data],
        data=data,
        row_numbers=list(range(2, rows + 2)),
        config=ValidationConfig(**config),
        today=TODAY,
    )


def find(report: TableReport, code: FindingCode, column: str | None = None) -> Finding | None:
    """Return the finding with that code (and column), if there is one."""
    for finding in report.findings:
        if finding.code is code and (column is None or column in finding.columns):
            return finding
    return None


def run_sql(data: Data, statements: list[str]) -> list[tuple[Any, ...]]:
    """Apply statements to a real DuckDB table and return its rows."""
    con = duckdb.connect()
    rows = len(next(iter(data.values())))
    frame = pl.DataFrame(
        {ROW_COLUMN: list(range(2, rows + 2)), **data},
        schema={ROW_COLUMN: pl.Int64, **dict.fromkeys(data, pl.String)},
    )
    con.register("incoming", frame)
    con.execute(f"CREATE TABLE {TARGET} AS SELECT * FROM incoming")
    for sql in statements:
        con.execute(sql)
    return con.execute(f"SELECT * EXCLUDE ({ROW_COLUMN}) FROM {TARGET} ORDER BY 1").fetchall()


def column_after(data: Data, statements: list[str]) -> list[Any]:
    """Like ``run_sql`` for one-column tables, in the original row order."""
    con_rows = run_sql(
        {"keep_order": [f"{i:06d}" for i in range(len(next(iter(data.values()))))], **data},
        statements,
    )
    return [row[1] for row in con_rows]
