"""One private folder and one DuckDB database per company."""

import re
import threading
import time
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import duckdb

BRONZE = "bronze"
SILVER = "silver"
GOLD = "gold"
PREVIOUS = "previous"
"""Copy of silver and gold from before the last apply."""
ROW_COLUMN = "_dg_row"
"""Column with the row number in the source file. User columns never start with ``_``."""

_COMPANY_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,62}")
# Names that Windows reserves for devices; a folder with that name misbehaves.
_RESERVED = {"con", "prn", "aux", "nul"} | {f"{d}{n}" for d in ("com", "lpt") for n in range(10)}

# On Windows an antivirus or OneDrive can hold the file for a moment: wait and try again.
_BUSY_WAITS = (0.05, 0.1, 0.2, 0.4)

_locks: defaultdict[Path, threading.RLock] = defaultdict(threading.RLock)


class InvalidCompanyIdError(ValueError):
    """The company ID has characters that could escape its folder."""


class Workspace:
    """Files and database of a single company. Never shared between companies."""

    def __init__(self, data_dir: Path, company_id: str, memory_limit: str = "1GB") -> None:
        if not _COMPANY_ID.fullmatch(company_id) or company_id in _RESERVED:
            raise InvalidCompanyIdError(company_id)
        self.company_id = company_id
        self.root = data_dir / "companies" / company_id
        self._memory_limit = memory_limit

    @property
    def files_dir(self) -> Path:
        """Folder with the original files, exactly as uploaded."""
        path = self.root / "files"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @contextmanager
    def connect(self) -> Iterator[duckdb.DuckDBPyConnection]:
        """Open the company's database, isolated from files, internet and Python.

        The configuration is locked, so no query can relax it later. One connection
        at a time per company keeps writes ordered.
        """
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / "company.duckdb"
        with _locks[path]:
            con = self._open(path)
            try:
                con.execute("SET lock_configuration = true")
                for schema in (BRONZE, SILVER, GOLD, PREVIOUS):
                    con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
                yield con
            finally:
                con.close()

    def _open(self, path: Path) -> duckdb.DuckDBPyConnection:
        config: dict[str, str | bool | int | float | list[str]] = {
            "enable_external_access": "false",
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
            "python_enable_replacements": "false",
            "memory_limit": self._memory_limit,
        }
        for wait in _BUSY_WAITS:
            try:
                return duckdb.connect(str(path), config=config)
            except duckdb.IOException:
                time.sleep(wait)
        return duckdb.connect(str(path), config=config)
