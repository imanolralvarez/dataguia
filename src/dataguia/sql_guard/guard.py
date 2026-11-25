"""The SQL Guard: no query reaches DuckDB without passing through here.

The query is read as a tree, never as text, and everything is forbidden unless it is in
a whitelist. What runs is the SQL written again from the checked tree, so nothing that
the parser didn't understand can slip through.
"""

from collections.abc import Collection, Mapping
from enum import StrEnum

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from dataguia.sql_guard.whitelist import FUNCTIONS, NAMED_FUNCTIONS, STRUCTURE
from dataguia.storage.workspace import GOLD, ROW_COLUMN, SILVER

DIALECT = "duckdb"
TARGET = "target"
MAX_SQL_LENGTH = 100_000


class GuardErrorCode(StrEnum):
    """Why a query was rejected. The UI translates ``errors.sql_<code>``."""

    PARSE_ERROR = "parse_error"
    TOO_LONG = "too_long"
    MULTIPLE_STATEMENTS = "multiple_statements"
    OPERATION_NOT_ALLOWED = "operation_not_allowed"
    TABLE_NOT_ALLOWED = "table_not_allowed"
    FUNCTION_NOT_ALLOWED = "function_not_allowed"
    SYNTAX_NOT_ALLOWED = "syntax_not_allowed"
    PROTECTED_COLUMN = "protected_column"
    TIMEOUT = "timeout"
    EXECUTION_ERROR = "execution_error"


class GuardError(Exception):
    """The query isn't safe or couldn't run."""

    def __init__(self, code: GuardErrorCode, detail: str = "") -> None:
        super().__init__(code.value)
        self.code = code
        self.detail = detail


def _parse_one(sql: str) -> exp.Expr:
    if len(sql) > MAX_SQL_LENGTH:
        raise GuardError(GuardErrorCode.TOO_LONG)
    try:
        statements = sqlglot.parse(sql, dialect=DIALECT)
    except (SqlglotError, RecursionError) as exc:
        raise GuardError(GuardErrorCode.PARSE_ERROR) from exc
    found = [statement for statement in statements if statement is not None]
    if not found:
        raise GuardError(GuardErrorCode.PARSE_ERROR)
    if len(found) > 1:
        raise GuardError(GuardErrorCode.MULTIPLE_STATEMENTS)
    return found[0]


def _only_args(node: exp.Expr, allowed: Collection[str]) -> bool:
    """Tell whether the node has no clauses besides the allowed ones."""
    return all(name in allowed for name, value in node.args.items() if value)


def _check_table(table: exp.Table, allowed: Collection[str]) -> None:
    """Only plain names. Files, functions and other schemas are not plain names."""
    is_plain = isinstance(table.this, exp.Identifier) and not table.db and not table.catalog
    if not is_plain or table.name.lower() not in allowed:
        raise GuardError(GuardErrorCode.TABLE_NOT_ALLOWED, table.name)


def _check_place(table: exp.Table, allowed: Mapping[str, Collection[str]]) -> None:
    """Check schema and name. The schema ``""`` is for names without schema."""
    is_plain = isinstance(table.this, exp.Identifier) and not table.catalog
    if not is_plain or table.name not in allowed.get(table.db, ()):
        raise GuardError(GuardErrorCode.TABLE_NOT_ALLOWED, table.name)


def _check_nodes(tree: exp.Expr, structure: Collection[type]) -> None:
    for node in tree.walk():
        if isinstance(node, exp.Anonymous):
            if node.name.lower() not in NAMED_FUNCTIONS:
                raise GuardError(GuardErrorCode.FUNCTION_NOT_ALLOWED, node.name)
        elif type(node) in structure or type(node) in FUNCTIONS:
            continue
        elif isinstance(node, exp.Func):
            raise GuardError(GuardErrorCode.FUNCTION_NOT_ALLOWED, node.sql_name())
        else:
            raise GuardError(GuardErrorCode.SYNTAX_NOT_ALLOWED, type(node).__name__)


def _to_sql(tree: exp.Expr) -> str:
    return tree.sql(DIALECT, comments=False)


class SqlGuard:
    """Checks queries. Each context (chat, cleaning) has its own whitelist."""

    def __init__(self, max_rows: int) -> None:
        self._max_rows = max_rows

    # ------------------------------------------------------------ chat

    def check_select(self, sql: str, tables: Collection[str]) -> str:
        """Accept only a read query over the given tables. Adds the row limit."""
        tree = _parse_one(sql)
        if not isinstance(tree, exp.Select | exp.SetOperation):
            raise GuardError(GuardErrorCode.OPERATION_NOT_ALLOWED)
        self._check_select_tables(tree, {table.lower() for table in tables})
        _check_nodes(tree, STRUCTURE)
        limited = exp.select("*").from_(tree.subquery("guarded")).limit(self._max_rows)
        return _to_sql(limited)

    @staticmethod
    def _check_select_tables(tree: exp.Expr, allowed: set[str]) -> None:
        """Check tables. A CTE may only use real tables and CTEs defined before it.

        The order matters: ``WITH a AS (SELECT * FROM x), x AS (...)`` reads the real
        table ``x`` inside ``a``, even if a CTE called ``x`` comes later. CTEs inside
        subqueries are rejected because their names are visible only there.
        """
        root = tree.args.get("with_")
        withs = list(tree.find_all(exp.With))
        if any(w is not root for w in withs) or (root and root.args.get("recursive")):
            raise GuardError(GuardErrorCode.SYNTAX_NOT_ALLOWED, "WITH")
        visible = set(allowed)
        inside_ctes: set[int] = set()
        for cte in root.expressions if root else []:
            for table in cte.this.find_all(exp.Table):
                _check_table(table, visible)
                inside_ctes.add(id(table))
            visible.add(cte.alias.lower())
        for table in tree.find_all(exp.Table):
            if id(table) not in inside_ctes:
                _check_table(table, visible)

    # ------------------------------------------------------------ cleaning

    def check_cleaning(self, sql: str, table: str, schema: str) -> str:
        """Accept only changes to ``target``, and point them at a copy of the data."""
        tree = _parse_one(sql)
        self._check_operation(tree)
        for found in tree.find_all(exp.Table):
            _check_table(found, {TARGET})
        _check_nodes(tree, STRUCTURE - {exp.With, exp.CTE} | {type(tree), exp.AlterColumn})
        self._check_protected(tree)
        for found in list(tree.find_all(exp.Table)):
            found.set("this", exp.to_identifier(table, quoted=True))
            found.set("db", exp.to_identifier(schema, quoted=True))
        return _to_sql(tree)

    # ------------------------------------------------------------ gold

    def check_model(
        self,
        sql: str,
        sources: Collection[str],
        targets: Collection[str],
        views: Collection[str],
    ) -> str:
        """Accept only ``CREATE TABLE gold.x AS SELECT`` over approved silver tables.

        This SQL is written by our code, never by the user or the AI. It is checked
        anyway, so a mistake in our code can't touch anything else.
        """
        tree = _parse_one(sql)
        query = tree.args.get("expression")
        if not (
            isinstance(tree, exp.Create)
            and tree.kind == "TABLE"
            and _only_args(tree, {"this", "kind", "expression", "replace"})
            and isinstance(tree.this, exp.Table)
            and isinstance(query, exp.Select | exp.SetOperation)
        ):
            raise GuardError(GuardErrorCode.OPERATION_NOT_ALLOWED)
        _check_place(tree.this, {GOLD: targets})
        for table in query.find_all(exp.Table):
            _check_place(table, {SILVER: sources, "": views})
        _check_nodes(query, STRUCTURE - {exp.With, exp.CTE})
        return _to_sql(tree)

    @staticmethod
    def _check_operation(tree: exp.Expr) -> None:
        match tree:
            case exp.Update():
                ok = _only_args(tree, {"this", "expressions", "where", "from_", "with_"})
            case exp.Delete():
                ok = _only_args(tree, {"this", "where", "using", "with_"})
            case exp.Alter():
                ok = _only_args(tree, {"this", "kind", "actions"}) and all(
                    isinstance(action, exp.AlterColumn)
                    and _only_args(action, {"this", "dtype", "using"})
                    and action.args.get("dtype")
                    for action in tree.args["actions"]
                )
            case _:
                ok = False
        if not ok:
            raise GuardError(GuardErrorCode.OPERATION_NOT_ALLOWED)

    @staticmethod
    def _check_protected(tree: exp.Expr) -> None:
        """The row number links every row with the original file, so it never changes."""
        if isinstance(tree, exp.Update):
            if not tree.expressions or not all(
                isinstance(e, exp.EQ) and isinstance(e.this, exp.Column) for e in tree.expressions
            ):
                raise GuardError(GuardErrorCode.PARSE_ERROR)
            changed = [assignment.this.name for assignment in tree.expressions]
        elif isinstance(tree, exp.Alter):
            changed = [action.this.name for action in tree.args["actions"]]
        else:
            changed = []
        if any(name.lower() == ROW_COLUMN for name in changed):
            raise GuardError(GuardErrorCode.PROTECTED_COLUMN)
