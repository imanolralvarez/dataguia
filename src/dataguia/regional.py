"""The business's own clock. Times are saved in UTC; days and hours are shown in its zone."""

import datetime as dt
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

DEFAULT_TIMEZONE = "America/Panama"


@lru_cache
def known_zones() -> frozenset[str]:
    """Zone names this computer knows, like ``America/Panama``."""
    return frozenset(available_timezones())


def zone(name: str) -> dt.tzinfo:
    """The zone with that name, or UTC if this computer doesn't have it."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return dt.UTC


def local_time(moment: dt.datetime, timezone: str = DEFAULT_TIMEZONE) -> dt.datetime:
    """A saved moment in the business's zone. One without zone is taken as UTC."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.UTC)
    return moment.astimezone(zone(timezone))


def local_day(moment: dt.datetime | None = None, timezone: str = DEFAULT_TIMEZONE) -> dt.date:
    """The business's day for that moment, or today."""
    return local_time(moment or dt.datetime.now(dt.UTC), timezone).date()
