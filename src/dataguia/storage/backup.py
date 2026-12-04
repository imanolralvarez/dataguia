"""A full backup of one company: to keep it, move it, or open it in Power BI or Excel.

The zip holds the original files byte by byte, the clean tables, the star model (CSV
for Excel and Parquet, which keeps the types, for Power BI), the audit log as a SQL
script and a manifest with what is inside. Nothing of another company ever goes in.
"""

import datetime as dt
import io
import json
import shutil
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import PurePosixPath

import polars as pl
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlglot import exp

from dataguia import __version__
from dataguia.audit.export import export_sql
from dataguia.audit.log import AuditLog
from dataguia.i18n import get_translator
from dataguia.settings import Locale
from dataguia.storage.metadata import Base, SourceFile
from dataguia.storage.workspace import GOLD, SILVER, Workspace

# Columns the app adds to follow each row; they mean nothing outside it.
_INTERNAL = "_dg_"
# Text that starts with one of these runs as a formula when Excel opens a CSV.
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_for_excel(frame: pl.DataFrame) -> pl.DataFrame:
    """Text that Excel would run as a formula gets a leading apostrophe (CSV only)."""
    texts = [name for name, kind in frame.schema.items() if kind == pl.String]
    if not texts:
        return frame
    risky = "^[" + "".join("\\" + c if c in "+-" else c for c in "=+-@\t\r") + "]"
    return frame.with_columns(
        pl.when(pl.col(name).str.contains(risky))
        .then(pl.lit("'") + pl.col(name))
        .otherwise(pl.col(name))
        .alias(name)
        for name in texts
    )


def _csv(frame: pl.DataFrame) -> bytes:
    out = io.BytesIO()
    # With a BOM, so Excel reads the accents right.
    safe_for_excel(frame).write_csv(out, include_bom=True)
    return out.getvalue()


def _parquet(frame: pl.DataFrame) -> bytes:
    out = io.BytesIO()
    frame.write_parquet(out)
    return out.getvalue()


def _unique(names: list[str]) -> list[str]:
    """Two files called the same keep both: the second becomes 'ventas (2).csv'."""
    seen: Counter[str] = Counter()
    result = []
    for name in names:
        seen[name] += 1
        if seen[name] > 1:
            path = PurePosixPath(name)
            result.append(f"{path.stem} ({seen[name]}){path.suffix}")
        else:
            result.append(name)
    return result


class DeleteNotConfirmedError(Exception):
    """Deleting a company needs its exact name typed again."""


class DeleteResult(BaseModel):
    """What was deleted."""

    files: int
    rows: int


class BackupService:
    """Builds the zip of a company."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        workspace: Callable[[str], Workspace],
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._workspace = workspace

    def delete(self, company_id: str, user: str, *, confirm: str) -> DeleteResult:
        """Delete the whole company. The exact name must be typed again."""
        if confirm != company_id:
            raise DeleteNotConfirmedError
        return delete_company(self._sessions, self._audit, self._workspace(company_id), user)

    def build(self, company_id: str, user: str) -> bytes:
        """The whole company as a zip. Only reads, and leaves a line in the log."""
        workspace = self._workspace(company_id)
        with self._sessions() as session:
            files = list(
                session.scalars(
                    select(SourceFile)
                    .where(SourceFile.company_id == company_id)
                    .order_by(SourceFile.uploaded_at)
                )
            )
        out = io.BytesIO()
        manifest: dict[str, object] = {
            "app": "DataGuía",
            "version": __version__,
            "company": company_id,
            "made_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "files": [],
            "clean_tables": {},
            "model": {},
        }
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            names = _unique([file.original_name for file in files])
            for file, name in zip(files, names, strict=True):
                archive.writestr(
                    f"originales/{name}", (workspace.files_dir / file.stored_name).read_bytes()
                )
                manifest["files"].append(  # type: ignore[attr-defined]
                    {"name": name, "sha256": file.sha256, "bytes": file.size_bytes}
                )
            with workspace.connect() as con:
                for schema, folder, key, formats in (
                    (SILVER, "tablas_limpias", "clean_tables", ("csv",)),
                    (GOLD, "modelo", "model", ("csv", "parquet")),
                ):
                    tables = [
                        str(row[0])
                        for row in con.execute(
                            "SELECT table_name FROM duckdb_tables() "
                            "WHERE schema_name = ? ORDER BY table_name",
                            [schema],
                        ).fetchall()
                    ]
                    for table in tables:
                        # Names come from DuckDB's own catalog, quoted by sqlglot.
                        query = exp.select("*").from_(exp.table_(table, db=schema, quoted=True))
                        frame = con.sql(query.sql("duckdb")).pl()
                        kept = [c for c in frame.columns if not c.startswith(_INTERNAL)]
                        frame = frame.select(kept)
                        manifest[key][table] = frame.height  # type: ignore[index]
                        if "csv" in formats:
                            archive.writestr(f"{folder}/{table}.csv", _csv(frame))
                        if "parquet" in formats:
                            archive.writestr(f"{folder}/{table}.parquet", _parquet(frame))
            archive.writestr("bitacora.sql", export_sql(self._audit.list(company_id)))
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.writestr("LEEME.txt", _readme())
        with self._sessions.begin() as session:
            self._audit.record(
                session,
                company_id,
                user,
                "backup_made",
                files=len(files),
                tables=len(manifest["clean_tables"]) + len(manifest["model"]),  # type: ignore[arg-type]
            )
        return out.getvalue()


def delete_company(
    sessions: sessionmaker[Session], audit: AuditLog, workspace: Workspace, user: str
) -> DeleteResult:
    """Delete every row and file of one company. Only a line saying so stays in the log."""
    company_id = workspace.company_id
    rows = 0
    with sessions.begin() as session:
        files = session.scalar(
            select(func.count()).select_from(SourceFile).where(SourceFile.company_id == company_id)
        )
        # Every metadata table keeps company_id: the audit log goes too.
        for table in Base.metadata.sorted_tables:
            if "company_id" in table.c:
                result = session.execute(delete(table).where(table.c.company_id == company_id))
                rows += getattr(result, "rowcount", 0) or 0
        audit.record(session, company_id, user, "company_deleted", files=files or 0, rows=rows)
    # Last, so a failure above leaves everything as it was.
    if workspace.root.exists():
        shutil.rmtree(workspace.root)
    return DeleteResult(files=files or 0, rows=rows)


def _readme() -> str:
    """What is inside, in both languages: the zip may travel to someone else."""
    translator = get_translator()
    return "\n\n".join(translator.t("backup.readme", locale) for locale in Locale) + "\n"
