"""Send the star model to the business's own Postgres, where any tool can read it.

Each company gets its own schema (``dataguia_<company>``). Every send replaces the
tables in one transaction: the database never holds half a model or repeated rows.
The password is a secret: it never reaches the screen, the log or an error.
"""

import re
from collections.abc import Callable, Iterator
from typing import Any
from urllib.parse import urlsplit

import polars as pl
import sqlalchemy as sa
from pydantic import BaseModel, SecretStr
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema
from sqlglot import exp

from dataguia.audit.log import AuditLog
from dataguia.storage.workspace import GOLD, Workspace

BATCH_ROWS = 5_000
# Columns the app adds to follow each row; they mean nothing outside it.
_INTERNAL = "_dg_"


class WarehouseNotConfiguredError(Exception):
    """No database to send to: DATAGUIA_WAREHOUSE_URL is not set."""


class WarehouseError(Exception):
    """The database didn't accept the model. Carries a code, never the password."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class WarehouseStatus(BaseModel):
    """Whether the model can be sent, and where. Never the password."""

    configured: bool
    target: str | None
    schema_name: str


class PublishResult(BaseModel):
    """What was sent: the schema and the rows of each table."""

    schema_name: str
    target: str
    tables: dict[str, int]


def schema_for(company_id: str) -> str:
    """The company's own schema in the business database."""
    return "dataguia_" + re.sub(r"[^a-z0-9]+", "_", company_id.lower()).strip("_")


def describe(url: SecretStr) -> str:
    """Where the model goes, for the screen: host, port and database, never the password."""
    parts = urlsplit(url.get_secret_value())
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.hostname}{port}{parts.path}"


def column_type(kind: pl.DataType) -> sa.types.TypeEngine[Any]:
    """The Postgres type that keeps the meaning of a model column."""
    if kind.is_integer():
        return sa.BigInteger()
    if isinstance(kind, pl.Decimal):
        return sa.Numeric(kind.precision or 18, kind.scale or 4)
    if kind.is_float():
        return sa.Float()
    if kind == pl.Boolean:
        return sa.Boolean()
    if kind == pl.Date:
        return sa.Date()
    if isinstance(kind, pl.Datetime):
        return sa.DateTime(timezone=kind.time_zone is not None)
    return sa.Text()


def _batches(frame: pl.DataFrame) -> Iterator[list[dict[str, object]]]:
    for start in range(0, frame.height, BATCH_ROWS):
        yield frame.slice(start, BATCH_ROWS).to_dicts()


class WarehouseService:
    """Publishes a company's model to the business's Postgres."""

    def __init__(
        self,
        url: SecretStr | None,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        workspace: Callable[[str], Workspace],
    ) -> None:
        self._url = url
        self._sessions = sessions
        self._audit = audit
        self._workspace = workspace

    @property
    def target(self) -> str | None:
        """Where the model would go, or None if there is no database set."""
        return describe(self._url) if self._url else None

    def _model(self, company_id: str) -> dict[str, pl.DataFrame]:
        frames: dict[str, pl.DataFrame] = {}
        with self._workspace(company_id).connect() as con:
            tables = [
                str(row[0])
                for row in con.execute(
                    "SELECT table_name FROM duckdb_tables() WHERE schema_name = ? ORDER BY 1",
                    [GOLD],
                ).fetchall()
            ]
            for table in tables:
                # Names come from DuckDB's own catalog, quoted by sqlglot.
                query = exp.select("*").from_(exp.table_(table, db=GOLD, quoted=True))
                frame = con.sql(query.sql("duckdb")).pl()
                frames[table] = frame.select(
                    [c for c in frame.columns if not c.startswith(_INTERNAL)]
                )
        return frames

    def publish(self, company_id: str, user: str) -> PublishResult:
        """Replace the company's tables in the business database, all or nothing."""
        if self._url is None:
            raise WarehouseNotConfiguredError
        frames = self._model(company_id)
        schema = schema_for(company_id)
        engine = sa.create_engine(self._url.get_secret_value(), pool_pre_ping=True)
        try:
            with engine.begin() as con:
                con.execute(CreateSchema(schema, if_not_exists=True))
                metadata = sa.MetaData(schema=schema)
                for name, frame in frames.items():
                    table = sa.Table(
                        name,
                        metadata,
                        *(sa.Column(c, column_type(t)) for c, t in frame.schema.items()),
                    )
                    table.drop(con, checkfirst=True)
                    table.create(con)
                    for rows in _batches(frame):
                        con.execute(table.insert(), rows)
        except sa.exc.OperationalError:
            # Without the original error: it may carry the address with the password.
            raise WarehouseError("warehouse_unreachable") from None
        except sa.exc.SQLAlchemyError:
            raise WarehouseError("warehouse_rejected") from None
        finally:
            engine.dispose()
        tables = {name: frame.height for name, frame in frames.items()}
        target = describe(self._url)
        with self._sessions.begin() as session:
            self._audit.record(
                session,
                company_id,
                user,
                "warehouse_published",
                target=target,
                schema=schema,
                tables=tables,
            )
        return PublishResult(schema_name=schema, target=target, tables=tables)
