"""SQL of the star model: facts (what happened) and dimensions (who, what, where)."""

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field

import polars as pl
from sqlglot import exp

from dataguia.storage.uploads import TableInfo
from dataguia.storage.workspace import GOLD, ROW_COLUMN, SILVER

UNKNOWN = "?"
"""Key of the "not identified" row, so no sale is lost when its code is empty."""
DATES_VIEW = "dates_in"
DIALECT = "duckdb"

PRODUCT_CODES = ("product_code", "code")
PRODUCT_NAMES = ("product",)
CUSTOMER_CODES = ("customer_id",)
CUSTOMER_NAMES = ("customer", "person_name")


@dataclass(frozen=True)
class Earlier:
    """An older load of the same source, without the days a newer load replaces."""

    info: TableInfo
    replaced: tuple[tuple[dt.date, dt.date], ...] = ()


@dataclass(frozen=True)
class SourceTable:
    """A clean table, its columns by meaning and their types.

    ``earlier`` are older loads of the same source (other months), stacked under it.
    """

    info: TableInfo
    concepts: dict[str, str]
    types: dict[str, str]
    earlier: tuple[Earlier, ...] = ()

    @property
    def tables(self) -> list[TableInfo]:
        """Every table it reads, the newest first."""
        return [self.info, *(part.info for part in self.earlier)]

    def column(self, *concepts: str) -> str | None:
        """First column with any of the meanings."""
        return next((self.concepts[c] for c in concepts if c in self.concepts), None)

    def is_number(self, column: str) -> bool:
        """Whether the clean column holds numbers."""
        return self.types[column].startswith(("DOUBLE", "BIGINT", "DECIMAL", "INTEGER"))


@dataclass(frozen=True)
class Entity:
    """Tables that describe the same thing, joined by the same key."""

    members: list[SourceTable]
    codes: tuple[str, ...]
    names: tuple[str, ...]
    by_code: bool
    strip_zeros: bool
    catalogs: frozenset[str] = field(default_factory=frozenset)
    """Names of the members that are a catalog, as opposed to a list of sales."""

    def key_column(self, table: SourceTable) -> str | None:
        """Column that identifies the thing in a table."""
        return table.column(*(self.codes if self.by_code else self.names))

    def key(self, table: SourceTable) -> str:
        """Expression of the key in a table."""
        column = self.key_column(table)
        if column is None:
            return f"'{UNKNOWN}'"
        return code_key(column, strip_zeros=self.strip_zeros) if self.by_code else name_key(column)


# ---------------------------------------------------------------- expressions


def quote(column: str) -> str:
    """Quote a column name."""
    return exp.column(column, quoted=True).sql(DIALECT)


def raw_code(column: str, *, strip_zeros: bool) -> str:
    """Comparable code, or an empty text."""
    text = f"UPPER(TRIM(CAST({quote(column)} AS VARCHAR)))"
    if not strip_zeros:
        return text
    stripped = f"NULLIF(REGEXP_REPLACE({text}, '^0+', ''), '')"
    # A code made only of zeros becomes "0", not an empty code.
    return f"COALESCE({stripped}, CASE WHEN {text} <> '' THEN '0' END)"


def code_key(column: str, *, strip_zeros: bool) -> str:
    """Key made from a code."""
    return f"COALESCE(NULLIF({raw_code(column, strip_zeros=strip_zeros)}, ''), '{UNKNOWN}')"


def name_key(column: str) -> str:
    """Key made from a name, ignoring capitals and accents."""
    text = f"LOWER(STRIP_ACCENTS(TRIM(CAST({quote(column)} AS VARCHAR))))"
    return f"COALESCE(NULLIF({text}, ''), '{UNKNOWN}')"


def _text(column: str | None) -> str:
    return f"TRIM(CAST({quote(column)} AS VARCHAR))" if column else "CAST(NULL AS VARCHAR)"


def _money(column: str | None) -> str:
    # Exact decimals: adding thousands of cents must not drift.
    return f"CAST({quote(column) if column else 'NULL'} AS DECIMAL(18, 4))"


def _clean_table(info: TableInfo) -> exp.Table:
    return exp.table_(info.name, db=SILVER, quoted=True)


def silver(table: SourceTable) -> exp.Table | exp.Subquery:
    """The clean table, with its older months stacked under it by column name."""
    if not table.earlier:
        return _clean_table(table.info)
    date = table.column("date", "order_date")
    query: exp.Query = exp.select("*").from_(_clean_table(table.info))
    for part in table.earlier:
        older = exp.select("*").from_(_clean_table(part.info))
        for first, last in part.replaced:
            if date is None:
                break
            between = f"DATE '{first.isoformat()}' AND DATE '{last.isoformat()}'"
            # Parentheses: several ranges are joined with AND.
            older = older.where(
                f"({quote(date)} IS NULL OR {quote(date)} NOT BETWEEN {between})", dialect=DIALECT
            )
        # BY NAME: a column only one month has is empty in the others.
        query = exp.Union(this=query, expression=older, distinct=False, by_name=True)
    return query.subquery(exp.to_identifier(table.info.name, quoted=True))


def gold(name: str, prefix: str = "") -> exp.Table:
    """A gold table. While it is being built its name has a prefix."""
    return exp.table_(f"{prefix}{name}", db=GOLD, quoted=True)


# Cents of rounding between a total and its parts.
_TIP_TOLERANCE = 0.02


def _tip_inside(table: SourceTable, amount: str, tip: str) -> str:
    """Whether the row's amount is its price plus the tip, with or without the tax."""
    quantity, price, tax = (table.column(c) for c in ("quantity", "price", "tax"))
    if not price:
        return "FALSE"
    base = f"{_money(price)} * {quote(quantity)}" if quantity else _money(price)
    rest = f"{amount} - {base} - {_money(tip)}"
    # The tax may be out already: the owner said so, or the column is "Total cobrado".
    return (
        f"COALESCE(ABS({rest}) <= {_TIP_TOLERANCE} "
        f"OR ABS({rest} - COALESCE({_money(tax)}, 0)) <= {_TIP_TOLERANCE}, FALSE)"
    )


def _select(table: SourceTable, columns: Sequence[str]) -> exp.Select:
    return exp.select(*columns, dialect=DIALECT).from_(silver(table))


def _union(first: exp.Query, rest: Sequence[exp.Query]) -> exp.Query:
    query = first
    for other in rest:
        query = exp.union(query, other, distinct=False, dialect=DIALECT)
    return query


def _create(name: str, prefix: str, query: exp.Query) -> str:
    create = exp.Create(this=gold(name, prefix), kind="TABLE", replace=True, expression=query)
    return create.sql(DIALECT)


class StarSql:
    """Writes the SQL of each table of the model."""

    # ------------------------------------------------------------ dimensions

    def dimension(self, name: str, entity: Entity, prefix: str = "") -> str:
        """One row per thing, gathering what every table knows about it.

        Catalogs go first: the name written in the catalog wins over the one in sales.
        """
        members = sorted(entity.members, key=lambda m: m.info.name not in entity.catalogs)
        is_product = name == "product"
        parts: list[exp.Query] = []
        for priority, member in enumerate(members):
            columns = [
                f"{entity.key(member)} AS entity_key",
                f"{_text(member.column(*entity.codes))} AS code",
                f"{_text(member.column(*entity.names))} AS name",
                f"{priority} AS priority",
                f"{int(member.info.name in entity.catalogs)} AS catalog",
            ]
            if is_product:
                cost = member.column("cost")
                cost = cost if cost and member.is_number(cost) else None
                columns += [
                    f"{_text(member.column('category'))} AS category",
                    f"{_money(cost)} AS cost",
                ]
            parts.append(_select(member, columns))
        names = ", ".join(
            f"MIN(CASE WHEN priority = {i} THEN name END)" for i in range(len(members))
        )
        extra = ["MAX(category) AS category", "MAX(cost) AS cost"] if is_product else []
        known = (
            exp.select(
                f"entity_key AS {name}_key",
                "MIN(code) AS code",
                f"COALESCE({names}) AS name",
                *extra,
                "MAX(catalog) = 1 AS in_catalog",
                dialect=DIALECT,
            )
            .from_(_union(parts[0], parts[1:]).subquery("parts"))
            .where(f"entity_key <> '{UNKNOWN}'", dialect=DIALECT)
            .group_by("entity_key", dialect=DIALECT)
        )
        nothing = ["CAST(NULL AS VARCHAR)", "CAST(NULL AS DECIMAL(18, 4))"] if is_product else []
        unknown = exp.select(
            f"'{UNKNOWN}'",
            "CAST(NULL AS VARCHAR)",
            "CAST(NULL AS VARCHAR)",
            *nothing,
            "FALSE",
            dialect=DIALECT,
        )
        return _create(f"dim_{name}", prefix, _union(known, [unknown]))

    def named_dimension(self, name: str, table: SourceTable, column: str, prefix: str = "") -> str:
        """A dimension that only has a name, such as the seller."""
        known = (
            exp.select(f"entity_key AS {name}_key", "MIN(name) AS name", dialect=DIALECT)
            .from_(
                _select(
                    table, [f"{name_key(column)} AS entity_key", f"{_text(column)} AS name"]
                ).subquery("parts")
            )
            .where(f"entity_key <> '{UNKNOWN}'", dialect=DIALECT)
            .group_by("entity_key", dialect=DIALECT)
        )
        unknown = exp.select(f"'{UNKNOWN}'", "CAST(NULL AS VARCHAR)", dialect=DIALECT)
        return _create(f"dim_{name}", prefix, _union(known, [unknown]))

    def dim_date(self, prefix: str = "") -> str:
        """The calendar, prepared in memory by ``calendar``."""
        query = exp.select("*").from_(DATES_VIEW)
        return _create("dim_date", prefix, query)

    # ------------------------------------------------------------ facts

    def fact_sales(
        self,
        table: SourceTable,
        product: Entity | None,
        customer: Entity | None,
        prefix: str = "",
    ) -> str:
        """One row per sale line, with the same rows as the clean table."""
        quantity, price, total = (table.column(c) for c in ("quantity", "price", "total"))
        columns = [f"{ROW_COLUMN} AS source_row"]
        date = table.column("date", "order_date")
        if date:
            columns.append(f"{quote(date)} AS date")
        if product:
            columns.append(f"{product.key(table)} AS product_key")
        if customer:
            columns.append(f"{customer.key(table)} AS customer_key")
        for name in ("seller", "branch"):
            if column := table.column(name):
                columns.append(f"{name_key(column)} AS {name}_key")
        if invoice := table.column("invoice"):
            columns.append(f"{_text(invoice)} AS invoice")
        if quantity:
            columns.append(f"CAST({quote(quantity)} AS DOUBLE) AS quantity")
        if price:
            columns.append(f"{_money(price)} AS unit_price")
        if total:
            amount = _money(total)
        elif with_tax := table.column("total_with_tax"):
            # The ITBMS is the DGI's money, not a sale: take it out of the charged total.
            amount = f"({_money(with_tax)} - COALESCE({_money(table.column('tax'))}, 0))"
        elif quantity:
            amount = f"ROUND({_money(price or '')} * {quote(quantity)}, 2)"
        else:
            amount = _money(price or "")
        if tip := table.column("tip"):
            # The tip is the staff's, not a sale: it leaves the total only where the row
            # proves it is inside (total = price + tax + tip). Elsewhere nothing changes.
            inside = _tip_inside(table, amount, tip)
            columns.append(f"{_money(tip)} AS tip")
            columns.append(f"{inside} AS tip_in_total")
            amount = f"(CASE WHEN {inside} THEN {amount} - {_money(tip)} ELSE {amount} END)"
        columns.append(f"CAST({amount} AS DECIMAL(18, 4)) AS total")
        negative = f"COALESCE({amount}, 0) < 0"
        if quantity:
            negative = f"{negative} OR COALESCE({quote(quantity)}, 0) < 0"
        columns.append(f"({negative}) AS is_return")
        return _create("fact_sales", prefix, _select(table, columns))

    def fact_stock(
        self, table: SourceTable, product: Entity, day: dt.date, prefix: str = ""
    ) -> str:
        """One row per product counted on a day."""
        columns = [
            f"{ROW_COLUMN} AS source_row",
            f"CAST('{day.isoformat()}' AS DATE) AS stock_date",
            f"{product.key(table)} AS product_key",
            f"CAST({quote(table.concepts['stock'])} AS DOUBLE) AS stock",
        ]
        return _create("fact_stock", prefix, _select(table, columns))

    def fact_expenses(self, table: SourceTable, prefix: str = "") -> str:
        """One row per expense."""
        amount = table.column("total", "price", "cost")
        columns = [f"{ROW_COLUMN} AS source_row"]
        if date := table.column("date"):
            columns.append(f"{quote(date)} AS date")
        columns += [
            f"{_text(table.column('expense'))} AS expense",
            f"{_money(amount)} AS amount",
        ]
        return _create("fact_expenses", prefix, _select(table, columns))


def calendar(first: dt.date, last: dt.date) -> pl.DataFrame:
    """Every day between two dates, without gaps, so charts don't skip empty days."""
    days = [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]
    return pl.DataFrame(
        {
            "date": pl.Series(days, dtype=pl.Date),
            "year": [d.year for d in days],
            "quarter": [(d.month - 1) // 3 + 1 for d in days],
            "month": [d.month for d in days],
            "day": [d.day for d in days],
            "weekday": [d.isoweekday() for d in days],
        }
    )
