"""A client that stopped sending files: when to return its data and delete it."""

import pytest

from dataguia.bi.clients import Retention, retention


@pytest.mark.parametrize(
    ("idle_days", "expected"),
    [
        (0, None),
        (31, None),
        (32, Retention.STALE),
        (46, Retention.STALE),
        (47, Retention.OVERDUE),
    ],
)
def test_a_month_without_files_then_the_days_to_delete(
    idle_days: int, expected: Retention | None
) -> None:
    assert retention(idle_days, stale_days=31, delete_days=15) is expected
