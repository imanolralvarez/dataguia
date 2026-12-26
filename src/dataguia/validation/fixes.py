"""SQL of every proposed correction.

All statements work on a table called ``target``. The cleaning service points that name
at a copy (the silver layer), so the bronze layer can't be touched by mistake.
"""

from collections.abc import Iterable, Sequence

from sqlglot import exp, parse_one

from dataguia.profiling.dates import (
    ISO_PATTERN,
    MONTH_NAME_PATTERN,
    MONTHS,
    NUMERIC_PATTERN,
    SERIAL_MAX,
    SERIAL_MIN,
    SERIAL_PATTERN,
    TIME_PATTERN,
)
from dataguia.profiling.numbers import (
    COMMA_PATTERN,
    PARENTHESES_PATTERN,
    POINT_PATTERN,
    SYMBOLS_PATTERN,
    NumberStyle,
)
from dataguia.profiling.types import ValueType
from dataguia.profiling.values import FALSE_WORDS, TRUE_WORDS
from dataguia.storage.workspace import ROW_COLUMN

TARGET = "target"
DIALECT = "duckdb"


def column_sql(name: str) -> str:
    """Quote a column name."""
    return exp.column(name, quoted=True).sql(DIALECT)


def literal(value: str) -> str:
    """Quote a text value."""
    return exp.Literal.string(value).sql(DIALECT)


def _values(values: Iterable[str]) -> str:
    return ", ".join(literal(value) for value in values)


def _text(name: str) -> str:
    return f"TRIM(CAST({column_sql(name)} AS VARCHAR))"


def _update(name: str, expression: str, where: str) -> str:
    return exp.update(
        TARGET,
        {column_sql(name): parse_one(expression, dialect=DIALECT)},
        where=where,
        dialect=DIALECT,
    ).sql(DIALECT)


# ---------------------------------------------------------------- text


def trim(name: str) -> str:
    """Remove spaces at both ends and repeated spaces inside."""
    tidy = rf"TRIM(REGEXP_REPLACE({column_sql(name)}, '\s+', ' ', 'g'))"
    return _update(name, tidy, f"{column_sql(name)} <> {tidy}")


def unify(name: str, canonical: str, variants: Sequence[str]) -> str:
    """Write every variant the same way."""
    return _update(name, literal(canonical), f"{column_sql(name)} IN ({_values(variants)})")


# ---------------------------------------------------------------- rows


def drop_duplicates(names: Sequence[str]) -> str:
    """Keep only the first of each group of identical rows."""
    group = ", ".join(column_sql(name) for name in names)
    first_rows = exp.select(f"MIN({ROW_COLUMN})").from_(TARGET).group_by(group, dialect=DIALECT)
    where = exp.column(ROW_COLUMN).isin(query=first_rows).not_()
    return exp.delete(TARGET, where=where, dialect=DIALECT).sql(DIALECT)


def drop_rows(rows: Iterable[int]) -> str:
    """Remove specific rows."""
    numbers = ", ".join(str(int(row)) for row in sorted(rows))
    where = f"{ROW_COLUMN} IN ({numbers})"
    return exp.delete(TARGET, where=where, dialect=DIALECT).sql(DIALECT)


def clear(name: str, rows: Iterable[int]) -> str:
    """Leave the cell empty in specific rows."""
    numbers = ", ".join(str(int(row)) for row in sorted(rows))
    return _update(name, "NULL", f"{ROW_COLUMN} IN ({numbers})")


# ---------------------------------------------------------------- numbers


def absolute(name: str) -> str:
    """Remove the minus sign."""
    number = f"TRY_CAST({column_sql(name)} AS DOUBLE)"
    return _update(name, f"ABS({number})", f"{number} < 0")


def recompute_total(quantity: str, price: str, total: str, tolerance: float) -> str:
    """Set the total to quantity times price where they disagree."""
    q, p, t = (f"TRY_CAST({column_sql(n)} AS DOUBLE)" for n in (quantity, price, total))
    product = f"ROUND({q} * {p}, 2)"
    return _update(total, product, f"ABS({t} - {q} * {p}) > {tolerance}")


def take_out_tax(total: str, tax: str) -> str:
    """Leave the total without its tax, in the rows where both can be read."""
    t, x = (f"TRY_CAST({column_sql(name)} AS DECIMAL(18, 4))" for name in (total, tax))
    return _update(total, f"{t} - {x}", f"{x} <> 0 AND {t} IS NOT NULL")


def _number_expression(text: str, style: NumberStyle) -> str:
    pattern = POINT_PATTERN if style is NumberStyle.POINT else COMMA_PATTERN
    is_negative = f"REGEXP_FULL_MATCH({text}, {literal(PARENTHESES_PATTERN)})"
    inside = (
        f"CASE WHEN {is_negative} THEN SUBSTRING({text}, 2, LENGTH({text}) - 2) ELSE {text} END"
    )
    clean = f"REGEXP_REPLACE({inside}, {literal(SYMBOLS_PATTERN)}, '', 'gi')"
    if style is NumberStyle.POINT:
        plain = f"REPLACE({clean}, ',', '')"
    else:
        plain = f"REPLACE(REPLACE({clean}, '.', ''), ',', '.')"
    sign = f"CASE WHEN {is_negative} THEN -1 ELSE 1 END"
    return (
        f"CASE WHEN REGEXP_FULL_MATCH({clean}, {literal(pattern)}) "
        f"THEN {sign} * TRY_CAST({plain} AS DECIMAL(28, 8)) END"
    )


# ---------------------------------------------------------------- dates


def _date_from(day: str, month: str, year: str) -> str:
    """Build a date, or NULL if it can't exist. Two-digit years follow the %y rule."""
    text = f"CONCAT({year}, '-', {month}, '-', {day})"
    return (
        f"CAST(CASE WHEN LENGTH({year}) = 4 THEN TRY_STRPTIME({text}, '%Y-%m-%d') "
        f"ELSE TRY_STRPTIME({text}, '%y-%m-%d') END AS DATE)"
    )


def _date_expression(name: str, day_first: bool) -> str:
    text = _text(name)
    plain = f"STRIP_ACCENTS(LOWER({text}))"

    def matches(source: str, pattern: str, time: str = TIME_PATTERN) -> str:
        return f"REGEXP_FULL_MATCH({source}, {literal(pattern + time)})"

    def group(source: str, pattern: str, number: int) -> str:
        return f"REGEXP_EXTRACT({source}, {literal('^' + pattern)}, {number})"

    day, month = (1, 2) if day_first else (2, 1)
    iso = _date_from(*(group(text, ISO_PATTERN, n) for n in (3, 2, 1)))
    numeric = _date_from(*(group(text, NUMERIC_PATTERN, n) for n in (day, month, 3)))
    name_of_month = group(plain, MONTH_NAME_PATTERN, 3)
    cases = " ".join(f"WHEN {literal(word)} THEN '{n}'" for word, n in MONTHS.items())
    by_name = _date_from(
        group(plain, MONTH_NAME_PATTERN, 1),
        f"CASE {name_of_month} {cases} ELSE '0' END",
        group(plain, MONTH_NAME_PATTERN, 5),
    )
    serial = f"TRY_CAST({text} AS INTEGER)"
    return (
        f"CASE WHEN {matches(text, ISO_PATTERN)} THEN {iso} "
        f"WHEN {matches(text, NUMERIC_PATTERN)} THEN {numeric} "
        f"WHEN {matches(plain, MONTH_NAME_PATTERN, TIME_PATTERN.lower())} THEN {by_name} "
        f"WHEN REGEXP_FULL_MATCH({text}, '{SERIAL_PATTERN}') "
        f"AND {serial} BETWEEN {SERIAL_MIN} AND {SERIAL_MAX} "
        f"THEN CAST('1899-12-30' AS DATE) + {serial} END"
    )


# ---------------------------------------------------------------- types

_SQL_TYPES = {
    ValueType.INTEGER: "BIGINT",
    ValueType.DECIMAL: "DOUBLE",
    ValueType.CURRENCY: "DECIMAL(18, 4)",
    ValueType.PERCENT: "DOUBLE",
    ValueType.DATE: "DATE",
    ValueType.BOOLEAN: "BOOLEAN",
}


def convert(
    name: str,
    value_type: ValueType,
    *,
    style: NumberStyle = NumberStyle.POINT,
    day_first: bool = True,
) -> str:
    """Change the type of a column. Values that don't fit become empty."""
    text = _text(name)
    if value_type is ValueType.DATE:
        expression = _date_expression(name, day_first)
    elif value_type is ValueType.BOOLEAN:
        word = f"LOWER({text})"
        expression = (
            f"CASE WHEN {word} IN ({_values(TRUE_WORDS)}) THEN TRUE "
            f"WHEN {word} IN ({_values(FALSE_WORDS)}) THEN FALSE END"
        )
    elif value_type is ValueType.PERCENT:
        number = _number_expression(f"REPLACE({text}, '%', '')", style)
        expression = f"CASE WHEN {text} LIKE '%\\%' ESCAPE '\\' THEN {number} / 100 END"
    else:
        expression = _number_expression(text, style)
    sql_type = _SQL_TYPES[value_type]
    sql = (
        f"ALTER TABLE {TARGET} ALTER COLUMN {column_sql(name)} "
        f"TYPE {sql_type} USING TRY_CAST({expression} AS {sql_type})"
    )
    return parse_one(sql, dialect=DIALECT).sql(DIALECT)
