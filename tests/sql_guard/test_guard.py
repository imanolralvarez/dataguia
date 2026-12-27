"""The SQL Guard: what it accepts, and every way people could try to get around it."""

import time

import duckdb
import pytest

from dataguia.profiling.numbers import NumberStyle
from dataguia.profiling.types import ValueType
from dataguia.sql_guard import GuardError, GuardErrorCode, SqlGuard, run_guarded
from dataguia.validation import fixes

Code = GuardErrorCode
GUARD = SqlGuard(max_rows=5)

# ---------------------------------------------------------------- cleaning

ALLOWED_CLEANING = [
    fixes.trim("a"),
    fixes.unify("a", "L'Oréal", ["x", "y"]),
    fixes.drop_duplicates(["a", "b"]),
    fixes.clear("a", [1, 2]),
    fixes.absolute("a"),
    fixes.recompute_total("a", "b", "c", 0.01),
    fixes.take_out_tax("order", "b"),
    *(
        fixes.convert("order", value_type, style=style, day_first=day_first)
        for value_type in (
            ValueType.INTEGER,
            ValueType.DECIMAL,
            ValueType.CURRENCY,
            ValueType.PERCENT,
            ValueType.DATE,
            ValueType.BOOLEAN,
        )
        for style in NumberStyle
        for day_first in (True, False)
    ),
    "UPDATE target SET a = 'x' WHERE b > 3 AND c IS NULL",
    "DELETE FROM target WHERE a = 'TOTAL'",
]


@pytest.mark.parametrize("sql", ALLOWED_CLEANING)
def test_every_proposed_fix_is_allowed(sql: str) -> None:
    assert GUARD.check_cleaning(sql, table="ventas", schema="silver")


def test_cleaning_is_redirected_to_the_copy() -> None:
    sql = GUARD.check_cleaning(fixes.drop_duplicates(["a"]), table="ventas", schema="silver")
    assert sql.count('"silver"."ventas"') == 2
    assert "target" not in sql


BAD_CLEANING = [
    ("UPDATE target SET a = 1; DROP TABLE target", Code.MULTIPLE_STATEMENTS),
    ("DROP TABLE target", Code.OPERATION_NOT_ALLOWED),
    ("CREATE TABLE x AS SELECT 1", Code.OPERATION_NOT_ALLOWED),
    ("INSERT INTO target VALUES (1)", Code.OPERATION_NOT_ALLOWED),
    ("TRUNCATE target", Code.OPERATION_NOT_ALLOWED),
    ("SELECT * FROM target", Code.OPERATION_NOT_ALLOWED),
    ("ATTACH 'x.db'", Code.OPERATION_NOT_ALLOWED),
    ("DETACH x", Code.OPERATION_NOT_ALLOWED),
    ("COPY target TO 'x.csv'", Code.OPERATION_NOT_ALLOWED),
    ("COPY target FROM 'x.csv'", Code.OPERATION_NOT_ALLOWED),
    ("PRAGMA database_list", Code.OPERATION_NOT_ALLOWED),
    ("SET enable_external_access = true", Code.OPERATION_NOT_ALLOWED),
    ("INSTALL httpfs", Code.OPERATION_NOT_ALLOWED),
    ("LOAD httpfs", Code.OPERATION_NOT_ALLOWED),
    ("CALL pragma_version()", Code.OPERATION_NOT_ALLOWED),
    ("EXPORT DATABASE 'x'", Code.PARSE_ERROR),
    ("VACUUM", Code.OPERATION_NOT_ALLOWED),
    (
        "MERGE INTO target USING target t ON true WHEN MATCHED THEN DELETE",
        Code.OPERATION_NOT_ALLOWED,
    ),
    ("ALTER TABLE target DROP COLUMN a", Code.OPERATION_NOT_ALLOWED),
    ("ALTER TABLE target RENAME TO x", Code.OPERATION_NOT_ALLOWED),
    ("ALTER TABLE target RENAME COLUMN a TO b", Code.OPERATION_NOT_ALLOWED),
    ("ALTER TABLE target ADD COLUMN z INT", Code.OPERATION_NOT_ALLOWED),
    ("ALTER TABLE target ALTER COLUMN a SET DEFAULT 1", Code.OPERATION_NOT_ALLOWED),
    ("ALTER TABLE target ALTER COLUMN a DROP NOT NULL", Code.OPERATION_NOT_ALLOWED),
    ("UPDATE bronze.ventas SET a = 1", Code.TABLE_NOT_ALLOWED),
    ("UPDATE other SET a = 1", Code.TABLE_NOT_ALLOWED),
    ("UPDATE main.target SET a = 1", Code.TABLE_NOT_ALLOWED),
    ("UPDATE target SET a = (SELECT b FROM secret)", Code.TABLE_NOT_ALLOWED),
    ("UPDATE target SET a = (SELECT sql FROM duckdb_tables())", Code.TABLE_NOT_ALLOWED),
    ("UPDATE target SET a = (SELECT 1 FROM read_csv('/etc/passwd'))", Code.TABLE_NOT_ALLOWED),
    (
        "UPDATE target SET a = (SELECT content FROM read_text('/etc/passwd'))",
        Code.TABLE_NOT_ALLOWED,
    ),
    ("UPDATE target SET a = (SELECT 1 FROM '/etc/passwd')", Code.TABLE_NOT_ALLOWED),
    ("UPDATE target SET a = (SELECT 1 FROM information_schema.tables)", Code.TABLE_NOT_ALLOWED),
    ("UPDATE target SET a = b.c FROM secret b", Code.TABLE_NOT_ALLOWED),
    ("DELETE FROM target USING secret s WHERE true", Code.TABLE_NOT_ALLOWED),
    ("UPDATE target SET a = getenv('PATH')", Code.FUNCTION_NOT_ALLOWED),
    ("UPDATE target SET a = current_setting('memory_limit')", Code.FUNCTION_NOT_ALLOWED),
    ("UPDATE target SET a = query('select 1')", Code.FUNCTION_NOT_ALLOWED),
    ("UPDATE target SET a = system('ls')", Code.FUNCTION_NOT_ALLOWED),
    ("UPDATE target SET a = repeat('x', 1000000000)", Code.FUNCTION_NOT_ALLOWED),
    ("UPDATE target SET a = read_text('x')", Code.FUNCTION_NOT_ALLOWED),
    ("UPDATE target SET a = 'x'.repeat(99)", Code.SYNTAX_NOT_ALLOWED),
    ("UPDATE target SET a = list_transform([1], x -> x)", None),
    ("WITH t AS (SELECT 1) UPDATE target SET a = 1", None),
    ("UPDATE target SET a = $1", None),
    ("UPDATE target SET a = 1 RETURNING *", None),
    ("UPDATE target SET _dg_row = 1", Code.PROTECTED_COLUMN),
    ('UPDATE target SET "_DG_ROW" = 1', Code.PROTECTED_COLUMN),
    ("ALTER TABLE target ALTER COLUMN _dg_row TYPE VARCHAR", Code.PROTECTED_COLUMN),
    ("UPDATE target SET", Code.PARSE_ERROR),
    ("UPDATE target SET (_dg_row, a) = (1, 2)", None),
    ("UPDATE target SET target._dg_row = 1", Code.PROTECTED_COLUMN),
    ("", Code.PARSE_ERROR),
    ("-- nothing", Code.PARSE_ERROR),
    ("esto no es sql !!", None),
    ("UPDATE target SET a = '" + "x" * 200_000 + "'", Code.TOO_LONG),
]


@pytest.mark.parametrize(("sql", "code"), BAD_CLEANING, ids=[s[:60] for s, _ in BAD_CLEANING])
def test_bad_cleaning_is_rejected(sql: str, code: GuardErrorCode | None) -> None:
    with pytest.raises(GuardError) as error:
        GUARD.check_cleaning(sql, table="ventas", schema="silver")
    if code is not None:
        assert error.value.code is code


def test_comments_can_not_hide_anything() -> None:
    sql = GUARD.check_cleaning(
        "UPDATE target /* ; DROP TABLE x */ SET a = 1 -- ; DROP TABLE y",
        table="ventas",
        schema="silver",
    )
    assert "DROP" not in sql


def test_text_that_looks_like_sql_is_just_text() -> None:
    sql = GUARD.check_cleaning(
        "UPDATE target SET a = 'x; DROP TABLE y'", table="ventas", schema="silver"
    )
    assert "'x; DROP TABLE y'" in sql


# ---------------------------------------------------------------- chat (read only)

ALLOWED_SELECTS = [
    "SELECT * FROM ventas",
    "SELECT a, SUM(b) AS t FROM ventas GROUP BY a HAVING SUM(b) > 3 ORDER BY t DESC LIMIT 3",
    "WITH m AS (SELECT a, COUNT(*) AS n FROM ventas GROUP BY a) SELECT * FROM m WHERE n > 1",
    "SELECT v.a, p.x FROM ventas v LEFT JOIN productos p ON v.a = p.a",
    "SELECT a FROM ventas UNION ALL SELECT a FROM productos",
    "SELECT a, ROW_NUMBER() OVER (PARTITION BY a ORDER BY b) FROM ventas",
    "SELECT DATE_TRUNC('month', fecha), AVG(b) FROM ventas GROUP BY 1",
]


@pytest.mark.parametrize("sql", ALLOWED_SELECTS)
def test_selects_are_allowed(sql: str) -> None:
    assert GUARD.check_select(sql, tables={"ventas", "productos"})


BAD_SELECTS = [
    ("UPDATE ventas SET a = 1", Code.OPERATION_NOT_ALLOWED),
    ("DELETE FROM ventas", Code.OPERATION_NOT_ALLOWED),
    ("SELECT 1; SELECT 2", Code.MULTIPLE_STATEMENTS),
    ("SELECT * FROM secret", Code.TABLE_NOT_ALLOWED),
    ("SELECT * FROM bronze.ventas", Code.TABLE_NOT_ALLOWED),
    ("SELECT * FROM read_csv_auto('x')", Code.TABLE_NOT_ALLOWED),
    ("SELECT * FROM 'x.parquet'", Code.TABLE_NOT_ALLOWED),
    ("SELECT * FROM glob('*')", Code.TABLE_NOT_ALLOWED),
    ("SELECT * FROM range(1000000000000)", Code.TABLE_NOT_ALLOWED),
    ("SELECT * FROM ventas, LATERAL (SELECT * FROM secret)", Code.TABLE_NOT_ALLOWED),
    ("SELECT (SELECT x FROM secret) FROM ventas", Code.TABLE_NOT_ALLOWED),
    ("SELECT getenv('HOME') FROM ventas", Code.FUNCTION_NOT_ALLOWED),
    ("SELECT * INTO x FROM ventas", None),
    ("WITH d AS (DELETE FROM ventas RETURNING *) SELECT * FROM d", None),
    ("WITH RECURSIVE r AS (SELECT 1 UNION ALL SELECT * FROM r) SELECT * FROM r", None),
    ("EXPLAIN ANALYZE SELECT * FROM ventas", Code.OPERATION_NOT_ALLOWED),
    ("DESCRIBE ventas", Code.OPERATION_NOT_ALLOWED),
    ("SHOW TABLES", Code.OPERATION_NOT_ALLOWED),
    ("FROM secret", Code.TABLE_NOT_ALLOWED),
    ("SELECT * FROM ventas FOR UPDATE", None),
]


@pytest.mark.parametrize(("sql", "code"), BAD_SELECTS, ids=[s[:60] for s, _ in BAD_SELECTS])
def test_bad_selects_are_rejected(sql: str, code: GuardErrorCode | None) -> None:
    with pytest.raises(GuardError) as error:
        GUARD.check_select(sql, tables={"ventas", "productos"})
    if code is not None:
        assert error.value.code is code


def test_a_cte_can_not_make_a_forbidden_table_reachable() -> None:
    with pytest.raises(GuardError):
        GUARD.check_select("WITH m AS (SELECT * FROM secret) SELECT * FROM m", tables={"ventas"})


@pytest.mark.parametrize(
    "sql",
    [
        "WITH a AS (SELECT * FROM secret), secret AS (SELECT 1) SELECT * FROM a",
        "WITH secret AS (SELECT * FROM secret) SELECT * FROM secret",
        "SELECT * FROM secret, (WITH secret AS (SELECT 1) SELECT * FROM secret) x",
    ],
)
def test_a_cte_can_not_lend_its_name_to_a_forbidden_table(sql: str) -> None:
    with pytest.raises(GuardError):
        GUARD.check_select(sql, tables={"ventas"})


def test_row_limit_always_applies() -> None:
    con = duckdb.connect()
    con.execute("CREATE TABLE ventas AS SELECT * FROM range(100) t(a)")
    for sql in ("SELECT * FROM ventas", "SELECT * FROM ventas LIMIT 50"):
        safe = GUARD.check_select(sql, tables={"ventas"})
        assert len(run_guarded(con, safe, timeout_seconds=5).rows) == 5


# ---------------------------------------------------------------- execution


def test_slow_queries_are_stopped() -> None:
    con = duckdb.connect()
    con.execute("CREATE TABLE ventas AS SELECT * FROM range(100000) t(a)")
    sql = GUARD.check_select(
        "SELECT SUM(x.a * y.a * z.a) FROM ventas x, ventas y, ventas z", tables={"ventas"}
    )
    start = time.monotonic()
    with pytest.raises(GuardError) as error:
        run_guarded(con, sql, timeout_seconds=0.5)
    assert error.value.code is Code.TIMEOUT
    assert time.monotonic() - start < 10


def test_execution_errors_do_not_leak_internal_details() -> None:
    con = duckdb.connect()
    with pytest.raises(GuardError) as error:
        run_guarded(con, "SELECT nope FROM nope", timeout_seconds=5)
    assert error.value.code is Code.EXECUTION_ERROR
    assert "nope" not in str(error.value)
