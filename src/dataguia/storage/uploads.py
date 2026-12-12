"""Bronze layer: store files untouched and load them as text tables."""

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePosixPath

import duckdb
import polars as pl
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlglot import exp

from dataguia.audit.log import AuditLog
from dataguia.ingestion import (
    ColumnName,
    IngestionError,
    IngestionErrorCode,
    IngestionLimits,
    RawTable,
    read_file,
)
from dataguia.ingestion.names import to_technical_name, unique_name
from dataguia.storage.metadata import BronzeTable, NotFoundError, SourceFile
from dataguia.storage.workspace import BRONZE, ROW_COLUMN, Workspace

BYTES_PER_MB = 1024 * 1024
MAX_FILENAME_LENGTH = 200
_INCOMING = "incoming"


class TableInfo(BaseModel):
    """A bronze table and its origin."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    file_id: str
    name: str
    sheet: str | None
    header_row: int | None
    row_count: int
    columns: list[ColumnName]
    created_at: dt.datetime


class UploadResult(BaseModel):
    """What an uploaded file became."""

    file_id: str
    original_name: str
    tables: list[TableInfo]


@dataclass(frozen=True)
class TableData:
    """Content of a table, column by column, with the source row numbers."""

    row_numbers: list[int]
    columns: dict[str, list[str | None]]


def clean_filename(raw: str) -> str:
    """Keep only the last part of the path and printable characters."""
    name = PurePosixPath(raw.replace("\\", "/")).name
    return "".join(c for c in name if c.isprintable()).strip()[-MAX_FILENAME_LENGTH:]


def _create_table_sql(name: str) -> str:
    target = exp.table_(name, db=BRONZE, quoted=True)
    source = exp.select("*").from_(_INCOMING)
    return exp.Create(this=target, kind="TABLE", expression=source).sql("duckdb")


def _to_frame(table: RawTable) -> pl.DataFrame:
    data: dict[str, pl.Series] = {ROW_COLUMN: pl.Series(table.row_numbers, dtype=pl.Int64)}
    for i, column in enumerate(table.columns):
        values = [row[i] for row in table.rows]
        data[column.technical] = pl.Series(values, dtype=pl.String)
    return pl.DataFrame(data)


class UploadService:
    """Loads files into a company's bronze layer and reads them back."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        workspace: Callable[[str], Workspace],
        limits: IngestionLimits,
        max_upload_mb: int,
        max_company_mb: int,
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._workspace = workspace
        self._limits = limits
        self._max_upload_mb = max_upload_mb
        self._max_company_mb = max_company_mb

    def load(self, company_id: str, user: str, filename: str, content: bytes) -> UploadResult:
        """Store a file and create one bronze table per sheet. All or nothing."""
        workspace = self._workspace(company_id)
        files_dir = workspace.files_dir
        filename = clean_filename(filename)
        if len(content) > self._max_upload_mb * BYTES_PER_MB:
            raise IngestionError(IngestionErrorCode.TOO_LARGE, limit_mb=self._max_upload_mb)
        raw_tables = read_file(filename, content, self._limits)

        file_id = uuid.uuid4().hex
        # The stored name never uses text typed by the user.
        path = files_dir / f"{file_id}{PurePosixPath(filename).suffix.lower()}"
        with workspace.connect() as con, self._sessions() as session:
            self._check_quota(session, company_id, len(content))
            try:
                path.write_bytes(content)
                con.begin()
                file = SourceFile(
                    id=file_id,
                    company_id=company_id,
                    original_name=filename,
                    stored_name=path.name,
                    sha256=hashlib.sha256(content).hexdigest(),
                    size_bytes=len(content),
                    uploaded_by=user,
                )
                session.add(file)
                session.flush()
                tables = self._create_tables(con, session, file, raw_tables, user)
                result = UploadResult(
                    file_id=file_id,
                    original_name=filename,
                    tables=[TableInfo.model_validate(table) for table in tables],
                )
                con.commit()
                session.commit()
            except BaseException:
                con.rollback()
                session.rollback()
                path.unlink(missing_ok=True)
                raise
        return result

    def list_tables(self, company_id: str) -> list[TableInfo]:
        """Return the company's bronze tables, oldest first."""
        with self._sessions() as session:
            query = (
                select(BronzeTable)
                .where(BronzeTable.company_id == company_id)
                .order_by(BronzeTable.created_at)
            )
            return [TableInfo.model_validate(table) for table in session.scalars(query)]

    def get_table(self, company_id: str, table_id: str) -> TableInfo:
        """Return one table. Raises ``NotFoundError`` if this company doesn't own it."""
        with self._sessions() as session:
            table = session.scalar(
                select(BronzeTable).where(
                    BronzeTable.company_id == company_id, BronzeTable.id == table_id
                )
            )
            if table is None:
                raise NotFoundError(table_id)
            return TableInfo.model_validate(table)

    def read_rows(self, company_id: str, table_id: str, limit: int | None = None) -> TableData:
        """Read a bronze table as text."""
        table = self.get_table(company_id, table_id)
        names = [column.technical for column in table.columns]
        query = (
            exp.select(*[exp.column(name, quoted=True) for name in (ROW_COLUMN, *names)])
            .from_(exp.table_(table.name, db=BRONZE, quoted=True))
            .order_by(exp.column(ROW_COLUMN, quoted=True))
        )
        if limit is not None:
            query = query.limit(limit)
        with self._workspace(company_id).connect() as con:
            rows = con.execute(query.sql("duckdb")).fetchall()
        return TableData(
            row_numbers=[row[0] for row in rows],
            columns={name: [row[i] for row in rows] for i, name in enumerate(names, start=1)},
        )

    def _check_quota(self, session: Session, company_id: str, new_bytes: int) -> None:
        used = session.scalar(
            select(func.coalesce(func.sum(SourceFile.size_bytes), 0)).where(
                SourceFile.company_id == company_id
            )
        )
        if (used or 0) + new_bytes > self._max_company_mb * BYTES_PER_MB:
            raise IngestionError(IngestionErrorCode.COMPANY_QUOTA, limit_mb=self._max_company_mb)

    def _create_tables(
        self,
        con: duckdb.DuckDBPyConnection,
        session: Session,
        file: SourceFile,
        raw_tables: list[RawTable],
        user: str,
    ) -> list[BronzeTable]:
        taken = set(
            session.scalars(
                select(BronzeTable.name).where(BronzeTable.company_id == file.company_id)
            )
        )
        created: list[BronzeTable] = []
        stem = PurePosixPath(file.original_name).stem
        # The clock can give every sheet the same instant: a microsecond apart keeps their order.
        start = dt.datetime.now(dt.UTC)
        for position, raw in enumerate(raw_tables):
            label = f"{stem} {raw.sheet}" if raw.sheet else stem
            name = unique_name(to_technical_name(label) or "table", taken)
            taken.add(name)
            sql = _create_table_sql(name)
            con.register(_INCOMING, _to_frame(raw))
            con.execute(sql)
            con.unregister(_INCOMING)
            table = BronzeTable(
                company_id=file.company_id,
                file_id=file.id,
                name=name,
                sheet=raw.sheet,
                header_row=raw.header_row,
                row_count=len(raw.rows),
                columns=[column.model_dump() for column in raw.columns],
                created_at=start + dt.timedelta(microseconds=position),
            )
            session.add(table)
            session.flush()
            self._audit.record(
                session,
                file.company_id,
                user,
                "file_loaded",
                sql,
                file=file.original_name,
                sheet=raw.sheet,
                table=name,
                rows=len(raw.rows),
            )
            created.append(table)
        return created
