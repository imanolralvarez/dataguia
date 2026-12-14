"""Once a day, the backup zip of every company in a dated folder; old days are deleted.

The zip is the same one "Your data -> Backup" gives, so any of them can be restored.
It is built by the API itself, so DuckDB files are never copied while they are written.
"""

import datetime as dt
import logging
import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)
NIGHTLY_USER = "respaldo-diario"
"""Name in the audit log for the backups nobody clicked."""
_DAY = "%Y-%m-%d"
_PARTIAL = ".incompleto"


class NightlyBackup:
    """Writes ``<folder>/<YYYY-MM-DD>/<company>.zip`` once per local day."""

    def __init__(
        self,
        folder: Path,
        companies: Callable[[], list[str]],
        build: Callable[[str, str], bytes],
        keep_days: int,
        zone: str,
    ) -> None:
        self._folder = folder
        self._companies = companies
        self._build = build
        self._keep = dt.timedelta(days=keep_days)
        self._zone = ZoneInfo(zone)

    def run_once(self, now: dt.datetime | None = None) -> Path | None:
        """Make today's folder if it isn't there yet. Returns it, or ``None`` if it was."""
        today = (now or dt.datetime.now(dt.UTC)).astimezone(self._zone).date()
        target = self._folder / today.strftime(_DAY)
        if target.exists():
            self._prune(today)
            return None
        # Written aside and renamed at the end: a half-made day is never taken as done.
        partial = self._folder / f"{target.name}{_PARTIAL}"
        shutil.rmtree(partial, ignore_errors=True)
        partial.mkdir(parents=True)
        for company in self._companies():
            try:
                (partial / f"{company}.zip").write_bytes(self._build(company, NIGHTLY_USER))
            except Exception:  # noqa: BLE001 - one broken company must not stop the rest
                logger.exception("The nightly backup of %s failed", company)
        partial.rename(target)
        logger.info("Nightly backup written to %s", target)
        self._prune(today)
        return target

    def _prune(self, today: dt.date) -> None:
        for day in self._folder.iterdir():
            try:
                made = dt.datetime.strptime(day.name, _DAY).date()
            except ValueError:
                continue  # not one of ours: never deleted
            if today - made > self._keep:
                shutil.rmtree(day)

    def run_safely(self) -> Path | None:
        """``run_once`` that logs a folder problem instead of raising: fixing it is enough."""
        try:
            return self.run_once()
        except OSError:
            logger.exception("The nightly backup folder can't be written")
            return None

    def run_every(self, period: dt.timedelta, stop: threading.Event) -> None:
        """Check now, then every ``period`` until ``stop`` is set."""
        self.run_safely()
        while not stop.wait(period.total_seconds()):
            self.run_safely()
