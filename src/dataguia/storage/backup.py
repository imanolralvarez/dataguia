"""A full backup of one company: to keep it, move it, or open it in Power BI or Excel.

The zip holds the original files byte by byte, the clean tables, the star model (CSV
for Excel and Parquet, which keeps the types, for Power BI), the audit log as a SQL
script and a manifest with what is inside. Nothing of another company ever goes in.

The ``restaurar/`` folder has the rest of what the app knows (decisions, rules, every
layer) so the zip can bring the company back, here or on another computer.
"""

import datetime as dt
import hashlib
import io
import json
import re
import shutil
import zipfile
from collections import Counter
from collections.abc import Callable
from pathlib import PurePosixPath
from typing import Any

import duckdb
import polars as pl
from pydantic import BaseModel
from sqlalchemy import DateTime, Integer, Table, delete, func, insert, select
from sqlalchemy.orm import Session, sessionmaker
from sqlglot import exp

from dataguia import __version__
from dataguia.audit.export import export_sql
from dataguia.audit.log import AuditLog
from dataguia.i18n import get_translator
from dataguia.settings import Locale
from dataguia.storage.metadata import Base, SourceFile
from dataguia.storage.uploads import BYTES_PER_MB
from dataguia.storage.workspace import BRONZE, GOLD, PREVIOUS, SILVER, Workspace

# Columns the app adds to follow each row; they mean nothing outside it.
_INTERNAL = "_dg_"
RESTORE_FORMAT = 1
"""Changes when what ``restaurar/`` holds changes; older zips are refused, not guessed."""
_RESTORE = "restaurar"
_METADATA = f"{_RESTORE}/metadatos.json"
_LAYERS = (BRONZE, SILVER, GOLD, PREVIOUS)
# Names that come from a zip and end up in a path or a table: nothing that can escape.
_TABLE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_]{0,127}")
_STORED_NAME = re.compile(r"[0-9a-f]{32}(\.[a-z0-9]{1,10})?")
# Parquet and the originals inflate a little when unzipped; more than this is not a backup.
_MAX_EXPANSION = 4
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


class RestoreError(Exception):
    """A backup that can't be restored here. ``code`` says why, for the person."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class RestoreResult(BaseModel):
    """What came back."""

    files: int
    tables: int


class BackupService:
    """Builds the zip of a company, and brings one back."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        workspace: Callable[[str], Workspace],
        max_company_mb: int,
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._workspace = workspace
        self.max_bytes = max_company_mb * BYTES_PER_MB
        """The largest zip that is read: a company never holds more than this."""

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
        restore: dict[str, dict[str, str]] = {"originals": {}, "sha256": {}}

        def put(archive: zipfile.ZipFile, name: str, data: bytes) -> None:
            archive.writestr(name, data)
            restore["sha256"][name] = hashlib.sha256(data).hexdigest()

        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
            names = _unique([file.original_name for file in files])
            for file, name in zip(files, names, strict=True):
                archive.writestr(
                    f"originales/{name}", (workspace.files_dir / file.stored_name).read_bytes()
                )
                manifest["files"].append(  # type: ignore[attr-defined]
                    {"name": name, "sha256": file.sha256, "bytes": file.size_bytes}
                )
                restore["originals"][file.id] = f"originales/{name}"
            with self._sessions() as session:
                put(archive, _METADATA, json.dumps(_dump(session, company_id)).encode())
            with workspace.connect() as con:
                # Every layer as it is, with the app's own columns: what restoring needs.
                for schema in _LAYERS:
                    for table in _tables(con, schema):
                        query = exp.select("*").from_(exp.table_(table, db=schema, quoted=True))
                        frame = con.sql(query.sql("duckdb")).pl()
                        put(archive, f"{_RESTORE}/{schema}/{table}.parquet", _parquet(frame))
                for schema, folder, key, formats in (
                    (SILVER, "tablas_limpias", "clean_tables", ("csv",)),
                    (GOLD, "modelo", "model", ("csv", "parquet")),
                ):
                    for table in _tables(con, schema):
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
            manifest["restore"] = {"format": RESTORE_FORMAT, **restore}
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

    def restore(self, company_id: str, user: str, content: bytes) -> RestoreResult:
        """Bring a backup back into an empty company. All or nothing; never overwrites."""
        backup = _read_backup(content, self.max_bytes)
        workspace = self._workspace(company_id)
        with self._sessions() as session:
            if _has_rows(session, company_id) or _has_tables(workspace):
                raise RestoreError("restore_not_empty")
            if _ids_taken(session, backup.metadata):
                raise RestoreError("restore_ids_taken")
        try:
            with workspace.connect() as con, self._sessions.begin() as session:
                con.begin()
                for (schema, table), frame in backup.layers.items():
                    con.register("_restoring", frame)
                    # Built as a tree, never as text: the names come from the zip.
                    create = exp.Create(
                        this=exp.table_(table, db=schema, quoted=True),
                        kind="TABLE",
                        expression=exp.select("*").from_("_restoring"),
                    )
                    con.execute(create.sql("duckdb"))
                    con.unregister("_restoring")
                for stored_name, data in backup.files.items():
                    (workspace.files_dir / stored_name).write_bytes(data)
                _load(session, company_id, backup.metadata)
                self._audit.record(
                    session,
                    company_id,
                    user,
                    "backup_restored",
                    source=backup.company,
                    files=len(backup.files),
                    tables=len(backup.layers),
                )
                # Last, so a failure above also cancels the tables.
                con.commit()
        except BaseException:
            # The company was empty: removing its folder leaves it as it was.
            shutil.rmtree(workspace.root, ignore_errors=True)
            raise
        return RestoreResult(files=len(backup.files), tables=len(backup.layers))


class _Backup(BaseModel):
    """A zip already checked, held in memory."""

    model_config = {"arbitrary_types_allowed": True}

    company: str
    metadata: dict[str, dict[str, Any]]
    layers: dict[tuple[str, str], pl.DataFrame]
    files: dict[str, bytes]


def _read_backup(content: bytes, max_bytes: int) -> _Backup:
    """Read only what the manifest names, check every piece, write nothing."""
    if len(content) > max_bytes:
        raise RestoreError("restore_too_large")
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
        manifest = json.loads(archive.read("manifest.json"))
        restore = manifest.get("restore") if isinstance(manifest, dict) else None
        if not isinstance(restore, dict) or restore.get("format") != RESTORE_FORMAT:
            raise RestoreError("restore_old_backup")
        hashes: dict[str, str] = restore["sha256"]
        originals: dict[str, str] = restore["originals"]
        wanted = [*hashes, *originals.values()]
        # The sizes in the zip are what reading returns at most: a zip bomb stops here.
        if sum(archive.getinfo(name).file_size for name in set(wanted)) > max_bytes * (
            _MAX_EXPANSION
        ):
            raise RestoreError("restore_too_large")

        def read(name: str) -> bytes:
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != hashes[name]:
                raise RestoreError("restore_damaged")
            return data

        metadata = json.loads(read(_METADATA))
        _check_metadata(metadata)
        layers = {}
        for name in hashes:
            if name == _METADATA:
                continue
            match PurePosixPath(name).parts:
                case (folder, layer, file) if (
                    folder == _RESTORE
                    and layer in _LAYERS
                    and file.endswith(".parquet")
                    and _TABLE_NAME.fullmatch(table := file.removesuffix(".parquet"))
                ):
                    layers[layer, table] = pl.read_parquet(io.BytesIO(read(name)))
                case _:
                    raise RestoreError("restore_damaged")
        files = {}
        for row in metadata["source_files"]["rows"]:
            data = archive.read(originals[row["id"]])
            if (
                not _STORED_NAME.fullmatch(row["stored_name"])
                or hashlib.sha256(data).hexdigest() != row["sha256"]
            ):
                raise RestoreError("restore_damaged")
            files[row["stored_name"]] = data
    except RestoreError:
        raise
    except (
        zipfile.BadZipFile,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        NotImplementedError,
        pl.exceptions.PolarsError,
    ) as error:
        raise RestoreError("restore_damaged") from error
    company = str(manifest.get("company", ""))
    return _Backup(company=company, metadata=metadata, layers=layers, files=files)


def _company_tables() -> list[Table]:
    """Metadata tables that belong to a company, parents first."""
    return [table for table in Base.metadata.sorted_tables if "company_id" in table.c]


def _dump(session: Session, company_id: str) -> dict[str, dict[str, Any]]:
    """Every metadata row of the company, as JSON, in the order it was written."""
    out = {}
    for table in _company_tables():
        query = (
            select(table)
            .where(table.c.company_id == company_id)
            .order_by(*table.primary_key.columns)
        )
        out[table.name] = {
            "columns": [column.name for column in table.c],
            "rows": [
                {key: _jsonable(value) for key, value in row.items()}
                for row in session.execute(query).mappings()
            ],
        }
    return out


def _jsonable(value: object) -> object:
    return value.isoformat() if isinstance(value, dt.datetime) else value


def _check_metadata(metadata: object) -> None:
    """Same tables and columns as this version: there are no migrations to adapt them."""
    if not isinstance(metadata, dict):
        raise RestoreError("restore_damaged")
    tables = {table.name: [column.name for column in table.c] for table in _company_tables()}
    if not set(metadata) <= set(tables):
        raise RestoreError("restore_other_version")
    # A table added after the backup was made: that version simply had nothing in it.
    for name in tables.keys() - metadata.keys():
        metadata[name] = {"columns": tables[name], "rows": []}
    for name, columns in tables.items():
        if metadata[name]["columns"] != columns:
            raise RestoreError("restore_other_version")
        if any(set(row) != set(columns) for row in metadata[name]["rows"]):
            raise RestoreError("restore_damaged")


def _autoincrement(table: Table) -> bool:
    """Whether the key is a number the database hands out (gold builds, the log)."""
    keys = list(table.primary_key.columns)
    return len(keys) == 1 and isinstance(keys[0].type, Integer)


def _has_rows(session: Session, company_id: str) -> bool:
    # The log may already have lines (a backup of the empty company); data may not.
    return any(
        session.scalar(select(func.count()).select_from(t).where(t.c.company_id == company_id))
        for t in _company_tables()
        if t.name != "audit_log"
    )


def _has_tables(workspace: Workspace) -> bool:
    if not workspace.root.exists():
        return False
    with workspace.connect() as con:
        return any(_tables(con, schema) for schema in _LAYERS)


def _ids_taken(session: Session, metadata: dict[str, dict[str, Any]]) -> bool:
    """Ids kept from the zip must be free: the original company may still be here."""
    for table in _company_tables():
        if _autoincrement(table) or table.name == "snapshots":
            continue
        (key,) = table.primary_key.columns
        ids = [row[key.name] for row in metadata[table.name]["rows"]]
        for start in range(0, len(ids), 500):
            chunk = ids[start : start + 500]
            if session.scalar(select(func.count()).select_from(table).where(key.in_(chunk))):
                return True
    return False


def _load(session: Session, company_id: str, metadata: dict[str, dict[str, Any]]) -> None:
    """Insert the rows under the new company. Numbered ids are handed out again."""
    gold: list[tuple[int, int]] = []  # (id in the zip, id here), in order

    def new_gold(old: int) -> int:
        # "Builds after N" must keep meaning the same builds.
        return max((new for was, new in gold if was <= old), default=0)

    # The snapshot points at gold builds: they go in first.
    for table in sorted(_company_tables(), key=lambda t: t.name == "snapshots"):
        dates = {column.name for column in table.c if isinstance(column.type, DateTime)}
        for raw in metadata[table.name]["rows"]:
            row: dict[str, Any] = {
                key: dt.datetime.fromisoformat(value) if key in dates and value else value
                for key, value in raw.items()
            }
            row["company_id"] = company_id
            if table.name == "snapshots":
                row["gold_id"] = new_gold(row["gold_id"])
                if isinstance(row["after"], dict) and "gold" in row["after"]:
                    row["after"] = {**row["after"], "gold": new_gold(row["after"]["gold"])}
            if _autoincrement(table):
                (key,) = table.primary_key.columns
                old = row.pop(key.name)
                new = session.scalar(insert(table).values(row).returning(key))
                if table.name == "gold_builds":
                    gold.append((old, new))
            else:
                session.execute(insert(table).values(row))
        session.flush()


def _tables(con: duckdb.DuckDBPyConnection, schema: str) -> list[str]:
    """Tables of a layer, without the temporary ones (they start with ``_``)."""
    rows = con.execute(
        "SELECT table_name FROM duckdb_tables() WHERE schema_name = ? ORDER BY table_name",
        [schema],
    ).fetchall()
    return [name for row in rows if not (name := str(row[0])).startswith("_")]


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
