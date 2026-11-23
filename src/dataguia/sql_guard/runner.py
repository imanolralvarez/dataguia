"""Run checked SQL with a time limit and without leaking internal errors."""

import threading
from dataclasses import dataclass
from typing import Any

import duckdb

from dataguia.sql_guard.guard import GuardError, GuardErrorCode


@dataclass(frozen=True)
class GuardedResult:
    """Names and rows returned by a query."""

    columns: list[str]
    rows: list[tuple[Any, ...]]


def run_guarded(
    con: duckdb.DuckDBPyConnection, safe_sql: str, timeout_seconds: float
) -> GuardedResult:
    """Run SQL that the Guard already approved, and stop it if it takes too long."""
    timer = threading.Timer(timeout_seconds, con.interrupt)
    timer.start()
    try:
        con.execute(safe_sql)
        # Fetching inside the limit: DuckDB may still be calculating at this point.
        rows = con.fetchall()
        columns = [column[0] for column in con.description or []]
    except duckdb.InterruptException as exc:
        raise GuardError(GuardErrorCode.TIMEOUT) from exc
    except duckdb.Error as exc:
        raise GuardError(GuardErrorCode.EXECUTION_ERROR) from exc
    finally:
        timer.cancel()
    return GuardedResult(columns, rows)
