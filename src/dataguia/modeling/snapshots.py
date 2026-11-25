"""Copy of the clean tables and the model from before the last "apply".

It serves two purposes: going back if something fails halfway, and undoing. Only one copy
is kept per company. Bronze is never part of it, because it never changes.
"""

from collections.abc import Callable
from typing import Any

import duckdb
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlglot import exp

from dataguia.audit.log import AuditLog
from dataguia.sql_guard import run_guarded
from dataguia.storage.metadata import GoldBuild, SilverBuild, Snapshot
from dataguia.storage.workspace import GOLD, PREVIOUS, SILVER, Workspace

DIALECT = "duckdb"
_LAYERS = (SILVER, GOLD)


def _table(name: str, schema: str) -> exp.Table:
    return exp.table_(name, db=schema, quoted=True)


def _copy_name(schema: str, name: str) -> str:
    return f"{schema}__{name}"


def _copy(source: exp.Table, target: exp.Table) -> str:
    query = exp.select("*").from_(source)
    return exp.Create(this=target, kind="TABLE", expression=query).sql(DIALECT)


def _drop(table: exp.Table) -> str:
    return f"DROP TABLE {table.sql(DIALECT)}"


class SnapshotService:
    """Takes and restores the copy of a company."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        workspace: Callable[[str], Workspace],
        timeout_seconds: float,
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._workspace = workspace
        self._timeout = timeout_seconds

    def take(self, company_id: str, user: str) -> None:
        """Copy the clean tables and the model as they are now."""
        with self._workspace(company_id).connect() as con, self._sessions.begin() as session:
            statements = [_drop(_table(name, PREVIOUS)) for name in self._names(con, PREVIOUS)]
            for schema in _LAYERS:
                for name in self._names(con, schema):
                    copy = _table(_copy_name(schema, name), PREVIOUS)
                    statements.append(_copy(_table(name, schema), copy))
            session.execute(delete(Snapshot).where(Snapshot.company_id == company_id))
            session.add(
                Snapshot(
                    company_id=company_id,
                    silver=self._silver_rows(session, company_id),
                    gold_id=self._last_gold(session, company_id),
                    after=None,
                )
            )
            sql = ";\n".join(statements) or None
            self._audit.record(session, company_id, user, "apply_started", sql)
            self._run_all(con, statements)

    def finish(self, company_id: str, user: str) -> None:
        """Remember how things ended, to undo only if nobody changed them later."""
        with self._sessions.begin() as session:
            snapshot = self._find(session, company_id)
            if snapshot:
                snapshot.after = self._state(session, company_id)
            self._audit.record(session, company_id, user, "applied")

    def recover(self, company_id: str, user: str) -> None:
        """Go back if the app stopped in the middle of an apply."""
        with self._sessions() as session:
            snapshot = self._find(session, company_id)
            unfinished = snapshot is not None and snapshot.after is None
        if unfinished:
            self.restore(company_id, user, "apply_failed")

    def can_restore(self, company_id: str) -> bool:
        """Whether the last thing that happened was a finished apply."""
        with self._sessions() as session:
            snapshot = self._find(session, company_id)
            return (
                snapshot is not None
                and snapshot.after is not None
                and snapshot.after == self._state(session, company_id)
            )

    def restore(self, company_id: str, user: str, action: str) -> None:
        """Put back the copy and forget it."""
        with self._workspace(company_id).connect() as con, self._sessions.begin() as session:
            snapshot = self._find(session, company_id)
            if snapshot is None:
                return
            statements = [
                _drop(_table(name, schema))
                for schema in _LAYERS
                for name in self._names(con, schema)
            ]
            for copy in self._names(con, PREVIOUS):
                schema, name = copy.split("__", 1)
                statements.append(_copy(_table(copy, PREVIOUS), _table(name, schema)))
                statements.append(_drop(_table(copy, PREVIOUS)))
            session.execute(delete(SilverBuild).where(SilverBuild.company_id == company_id))
            for row in snapshot.silver:
                session.add(SilverBuild(company_id=company_id, **row))
            session.execute(
                delete(GoldBuild).where(
                    GoldBuild.company_id == company_id, GoldBuild.id > snapshot.gold_id
                )
            )
            session.delete(snapshot)
            self._audit.record(session, company_id, user, action, ";\n".join(statements) or None)
            # Last, so an error here also cancels the changes above.
            self._run_all(con, statements)

    # ------------------------------------------------------------ helpers

    def _run_all(self, con: duckdb.DuckDBPyConnection, statements: list[str]) -> None:
        con.begin()
        try:
            for sql in statements:
                run_guarded(con, sql, self._timeout)
            con.commit()
        except BaseException:
            con.rollback()
            raise

    def _names(self, con: duckdb.DuckDBPyConnection, schema: str) -> list[str]:
        """Tables of a schema, without the temporary ones."""
        query = (
            exp.select("table_name")
            .from_("duckdb_tables")
            .where(exp.column("schema_name").eq(schema))
            .order_by("table_name")
        )
        rows = run_guarded(con, query.sql(DIALECT), self._timeout).rows
        return [name for row in rows if not (name := str(row[0])).startswith("_")]

    @staticmethod
    def _find(session: Session, company_id: str) -> Snapshot | None:
        return session.scalar(select(Snapshot).where(Snapshot.company_id == company_id))

    @staticmethod
    def _silver_rows(session: Session, company_id: str) -> list[dict[str, Any]]:
        query = (
            select(SilverBuild)
            .where(SilverBuild.company_id == company_id)
            .order_by(SilverBuild.table_id)
        )
        return [
            {
                "table_id": build.table_id,
                "build_id": build.build_id,
                "signature": build.signature,
            }
            for build in session.scalars(query)
        ]

    @staticmethod
    def _last_gold(session: Session, company_id: str) -> int:
        query = select(func.max(GoldBuild.id)).where(GoldBuild.company_id == company_id)
        return session.scalar(query) or 0

    def _state(self, session: Session, company_id: str) -> dict[str, Any]:
        return {
            "silver": [row["build_id"] for row in self._silver_rows(session, company_id)],
            "gold": self._last_gold(session, company_id),
        }
