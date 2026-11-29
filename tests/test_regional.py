"""Days and hours are the business's, not the server's (UTC)."""

import datetime as dt
from pathlib import Path

import pytest
from pydantic import ValidationError

from dataguia.regional import local_day, local_time
from dataguia.settings import Settings
from dataguia.validation import ValidationConfig

# 23:30 on the 28th in Panama is already 04:30 on the 29th in UTC.
EVENING_UTC = dt.datetime(2026, 11, 29, 4, 30, tzinfo=dt.UTC)


def test_the_day_is_the_business_day() -> None:
    assert local_day(EVENING_UTC, "America/Panama") == dt.date(2026, 11, 28)
    assert local_day(EVENING_UTC, "UTC") == dt.date(2026, 11, 29)


def test_a_time_without_zone_is_utc() -> None:
    # SQLite gives dates back without their zone; we always save them in UTC.
    naive = EVENING_UTC.replace(tzinfo=None)
    assert local_day(naive, "America/Panama") == dt.date(2026, 11, 28)
    assert local_time(naive, "America/Panama").hour == 23


def test_now_is_today_in_the_zone() -> None:
    assert (
        local_day(timezone="America/Panama")
        == dt.datetime.now(local_time(EVENING_UTC, "America/Panama").tzinfo).date()
    )


def test_panama_by_default(tmp_path: Path) -> None:
    assert ValidationConfig().timezone == "America/Panama"
    assert Settings(data_dir=tmp_path).validation.timezone == "America/Panama"


@pytest.mark.parametrize("name", ["", "Mars/Olympus", "../etc/passwd"])
def test_unknown_zones_are_rejected(name: str) -> None:
    with pytest.raises(ValidationError):
        ValidationConfig(timezone=name)
