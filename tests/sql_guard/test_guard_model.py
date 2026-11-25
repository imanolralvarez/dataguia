"""The gold context: only CREATE TABLE gold.x AS SELECT over approved silver tables."""

import pytest

from dataguia.sql_guard import GuardError, GuardErrorCode, SqlGuard

Code = GuardErrorCode
GUARD = SqlGuard(max_rows=5)


def _check(sql: str) -> str:
    return GUARD.check_model(sql, sources={"ventas"}, targets={"fact_sales"}, views={"dates_in"})


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE gold.fact_sales AS SELECT a, SUM(b) AS t FROM silver.ventas GROUP BY a",
        "CREATE OR REPLACE TABLE gold.fact_sales AS SELECT * FROM dates_in",
        "CREATE TABLE gold.fact_sales AS SELECT a FROM silver.ventas UNION ALL SELECT '?'",
        "CREATE TABLE gold.fact_sales AS SELECT k FROM (SELECT a AS k FROM silver.ventas) AS s",
    ],
)
def test_allowed(sql: str) -> None:
    assert _check(sql).startswith("CREATE")


BAD = [
    ("SELECT * FROM silver.ventas", Code.OPERATION_NOT_ALLOWED),
    ("DROP TABLE gold.fact_sales", Code.OPERATION_NOT_ALLOWED),
    ("CREATE VIEW gold.fact_sales AS SELECT * FROM silver.ventas", Code.OPERATION_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales (a INT)", Code.OPERATION_NOT_ALLOWED),
    ("CREATE TEMP TABLE gold.fact_sales AS SELECT 1", Code.OPERATION_NOT_ALLOWED),
    ("CREATE TABLE IF NOT EXISTS gold.fact_sales AS SELECT 1", Code.OPERATION_NOT_ALLOWED),
    ("CREATE TABLE gold.other AS SELECT 1", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE silver.fact_sales AS SELECT 1", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE fact_sales AS SELECT 1", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE x.gold.fact_sales AS SELECT 1", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales AS SELECT * FROM silver.secret", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales AS SELECT * FROM bronze.ventas", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales AS SELECT * FROM ventas", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales AS SELECT * FROM gold.fact_sales", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales AS SELECT * FROM read_csv('x')", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales AS SELECT * FROM 'x.csv'", Code.TABLE_NOT_ALLOWED),
    ("CREATE TABLE gold.fact_sales AS SELECT * FROM range(10)", Code.TABLE_NOT_ALLOWED),
    (
        "CREATE TABLE gold.fact_sales AS SELECT (SELECT x FROM silver.secret) FROM silver.ventas",
        Code.TABLE_NOT_ALLOWED,
    ),
    ("CREATE TABLE gold.fact_sales AS SELECT getenv('A')", Code.FUNCTION_NOT_ALLOWED),
    (
        "CREATE TABLE gold.fact_sales AS WITH s AS (SELECT 1 AS a) SELECT * FROM s",
        None,
    ),
    (
        "CREATE TABLE gold.fact_sales AS SELECT 1; DROP TABLE gold.fact_sales",
        Code.MULTIPLE_STATEMENTS,
    ),
    ("", Code.PARSE_ERROR),
]


@pytest.mark.parametrize(("sql", "code"), BAD, ids=[s[:70] for s, _ in BAD])
def test_rejected(sql: str, code: GuardErrorCode | None) -> None:
    with pytest.raises(GuardError) as error:
        _check(sql)
    if code is not None:
        assert error.value.code is code


def test_the_other_contexts_still_reject_create() -> None:
    sql = "CREATE TABLE gold.fact_sales AS SELECT 1"
    with pytest.raises(GuardError):
        GUARD.check_select(sql, tables={"fact_sales"})
    with pytest.raises(GuardError):
        GUARD.check_cleaning(sql, table="x", schema="silver")
