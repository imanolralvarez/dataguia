"""The public demo: one temporary company per visitor, deleted once it sits idle.

A demo company is named ``demo-`` plus 16 random hex characters, so nobody can guess
someone else's. Only companies with that name are ever swept.
"""

import datetime as dt
import logging
import re
import secrets
import threading
from collections.abc import Callable
from pathlib import Path

from dataguia.ingestion import IngestionError, IngestionErrorCode
from dataguia.storage.backup import DeleteResult

logger = logging.getLogger(__name__)

BYTES_PER_MB = 1024 * 1024

PREFIX = "demo-"
_DEMO_ID = re.compile(r"demo-[0-9a-f]{16}")
SWEEPER = "demo-cleanup"
"""The user name the audit log shows for deletions made by the sweep."""


def new_company() -> str:
    """A fresh, unguessable demo company name."""
    return PREFIX + secrets.token_hex(8)


def is_demo(company_id: str) -> bool:
    """Whether the name is one the demo made."""
    return _DEMO_ID.fullmatch(company_id) is not None


def last_change(folder: Path) -> dt.datetime:
    """When anything inside the folder last changed (UTC)."""
    stamps = [folder.stat().st_mtime]
    stamps += [path.stat().st_mtime for path in folder.rglob("*")]
    return dt.datetime.fromtimestamp(max(stamps), tz=dt.UTC)


class DemoSweeper:
    """Deletes demo companies nobody touched for ``keep``."""

    def __init__(
        self,
        companies_dir: Path,
        delete: Callable[[str], DeleteResult],
        keep: dt.timedelta,
    ) -> None:
        self._companies_dir = companies_dir
        self._delete = delete
        self._keep = keep

    def sweep(self, now: dt.datetime | None = None) -> list[str]:
        """Delete the idle demo companies and return their names."""
        if not self._companies_dir.is_dir():
            return []
        now = now or dt.datetime.now(dt.UTC)
        gone = []
        for folder in sorted(self._companies_dir.iterdir()):
            if not folder.is_dir() or not is_demo(folder.name):
                continue
            try:
                if now - last_change(folder) < self._keep:
                    continue
                self._delete(folder.name)
            except OSError:
                # A file in use or already gone: the next sweep tries again.
                logger.warning("Could not delete the demo company %s yet", folder.name)
                continue
            gone.append(folder.name)
        if gone:
            logger.info("Deleted %d idle demo companies", len(gone))
        return gone

    def used_mb(self) -> float:
        """Space taken by every demo company together."""
        if not self._companies_dir.is_dir():
            return 0
        total = sum(
            path.stat().st_size
            for folder in self._companies_dir.iterdir()
            if folder.is_dir() and is_demo(folder.name)
            for path in folder.rglob("*")
            if path.is_file()
        )
        return total / BYTES_PER_MB

    def make_room(self, limit_mb: int) -> None:
        """Before an upload: sweep if the demo is full, and refuse if it still is."""
        if self.used_mb() < limit_mb:
            return
        self.sweep()
        if self.used_mb() >= limit_mb:
            raise IngestionError(IngestionErrorCode.DEMO_FULL)

    def run_every(self, period: dt.timedelta, stop: threading.Event) -> None:
        """Sweep until ``stop`` is set. Meant for a background thread."""
        while not stop.wait(period.total_seconds()):
            try:
                self.sweep()
            except Exception:  # noqa: BLE001 - the sweep must never take the API down
                logger.exception("The demo sweep failed")
