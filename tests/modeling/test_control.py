"""The control total: what the client's own register says, against the published month."""

import datetime as dt
from calendar import monthrange
from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.modeling.control import check_month, quiet_days
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.modeling.gold_models import (
    ControlCheck,
    ControlReason,
    ControlRequest,
    GoldBuildInfo,
)
from dataguia.regional import local_day
from dataguia.settings import Settings


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _publish(container: Container, company: str, name: str, content: bytes) -> None:
    """Upload a file, accept every safe fix and publish the numbers."""
    for table in container.uploads.load(company, "ana", name, content).tables:
        for card in container.cleaning.diagnose(company, table.id).cards:
            action = Action.ACCEPT if card.finding.default_option else Action.IGNORE
            request = DecisionRequest(action=action)
            container.cleaning.decide(company, "ana", table.id, card.finding.id, request)
    review = container.review.review(company)
    container.review.apply(company, "ana", None, review.token)


def _sales(month: int, skip: tuple[int, ...] = ()) -> bytes:
    """One sale of 10 a day, 28 days, without the days in ``skip``."""
    rows = "".join(f"{d:02d}/{month:02d}/2026,F{d},10\n" for d in range(1, 29) if d not in skip)
    return f"Fecha,Factura,Total\n{rows}".encode()


def _note(container: Container, month: str, total: float | None, company: str = "acme") -> None:
    container.gold.note_control(company, "ana", ControlRequest(month=month, total=total))


def _check(container: Container, company: str = "acme") -> ControlCheck:
    check = container.gold.status(company).control
    assert check is not None
    return check


def test_nobody_typed_a_total_yet(container: Container) -> None:
    _publish(container, "acme", "enero.csv", _sales(1))
    check = _check(container)
    assert (check.month, check.report) == ("2026-01", 280)
    assert check.control is None
    assert check.matches is None
    assert check.difference is None
    assert check.reason is None


def test_the_month_matches_what_the_register_says(container: Container) -> None:
    _publish(container, "acme", "enero.csv", _sales(1))
    _note(container, "2026-01", 280)
    assert _check(container).matches is True
    assert _check(container).difference == 0
    assert "control_total_noted" in {entry.action for entry in container.audit.list("acme")}


def test_a_sale_that_is_not_in_the_file_is_noticed(container: Container) -> None:
    _publish(container, "acme", "enero.csv", _sales(1))
    _note(container, "2026-01", 290)
    assert _check(container).matches is False
    assert _check(container).difference == -10


def test_the_last_number_typed_counts_and_an_empty_one_clears_it(container: Container) -> None:
    _publish(container, "acme", "enero.csv", _sales(1))
    _note(container, "2026-01", 2800)
    _note(container, "2026-01", 280)
    assert _check(container).matches is True
    _note(container, "2026-01", None)
    assert _check(container).control is None
    # Saving the same thing again says nothing new.
    before = len(container.audit.list("acme"))
    _note(container, "2026-01", None)
    assert len(container.audit.list("acme")) == before


def test_a_number_waits_for_its_month(container: Container) -> None:
    """The month may still have questions when its total is typed."""
    _publish(container, "acme", "enero.csv", _sales(1))
    _note(container, "2026-02", 280)
    assert _check(container).control is None
    _publish(container, "acme", "febrero.csv", _sales(2))
    assert _check(container).month == "2026-02"
    assert _check(container).matches is True


def test_the_number_of_a_company_is_only_its_own(container: Container) -> None:
    _publish(container, "acme", "enero.csv", _sales(1))
    _publish(container, "otra", "enero.csv", _sales(1))
    _note(container, "2026-01", 999, company="otra")
    assert _check(container).control is None
    assert _check(container, "otra").control == 999


def test_the_days_the_file_does_not_have_are_the_reason(container: Container) -> None:
    _publish(container, "acme", "enero.csv", _sales(1, skip=(14, 15)))
    _note(container, "2026-01", 280)
    check = _check(container)
    assert check.reason == ControlReason.DAYS
    assert check.quiet_days == [dt.date(2026, 1, 14), dt.date(2026, 1, 15)]


def test_a_register_that_does_not_subtract_returns(container: Container) -> None:
    content = _sales(1) + b"28/01/2026,F99,-25\n"
    _publish(container, "acme", "enero.csv", content)
    _note(container, "2026-01", 280)
    check = _check(container)
    assert (check.report, check.difference) == (255, -25)
    assert check.reason == ControlReason.RETURNS


def _pair(report: float, control: float, **more: object) -> ControlCheck:
    return ControlCheck(month="2026-01", report=report, control=control, **more)  # type: ignore[arg-type]


def test_up_to_a_balboa_a_month_is_rounding() -> None:
    assert _pair(2035.50, 2036.50).matches is True
    assert _pair(2035.50, 2036.51).matches is False
    # The difference is said anyway.
    assert _pair(2035.50, 2035.45).difference == 0.05
    assert _pair(2035.50, 2035.45).reason is None


@pytest.mark.parametrize(
    ("check", "reason"),
    [
        (_pair(1000, 1070), ControlReason.TAX),
        (_pair(1070, 1000), ControlReason.TAX_IN_FILE),
        (_pair(1000, 1025, returns=-25), ControlReason.RETURNS),
        (_pair(1000, 1040), ControlReason.MISSING),
        (_pair(1000, 1040, quiet_days=[dt.date(2026, 1, 14)]), ControlReason.DAYS),
        (_pair(1040, 1000), ControlReason.EXTRA),
        # A day without sales can't make the report bigger.
        (_pair(1040, 1000, quiet_days=[dt.date(2026, 1, 14)]), ControlReason.EXTRA),
    ],
)
def test_where_to_look_comes_from_fixed_rules(check: ControlCheck, reason: ControlReason) -> None:
    assert check.reason == reason


def _build(*months: str) -> GoldBuildInfo:
    return GoldBuildInfo(
        built_at=dt.datetime(2026, 12, 5, tzinfo=dt.UTC),
        published=True,
        stock_date=None,
        tables={},
        tests=[],
        metrics=[],
        dictionary=[],
        by_month={month: {"net_sales": 100.0} for month in months},
        returns={months[-1]: -5} if months else {},
        quiet_days=[dt.date(2026, 11, 14), dt.date(2026, 12, 3)],
    )


def test_the_month_to_compare_is_the_one_that_ended() -> None:
    """A month still going on can't match the register's closing yet."""
    today = dt.date(2026, 12, 5)
    check = check_month(_build("2026-11", "2026-12"), {"2026-11": 100}, today)
    assert check is not None
    assert (check.month, check.matches) == ("2026-11", True)
    assert check.quiet_days == [dt.date(2026, 11, 14)]
    assert check.returns == 0
    # An older file: the last month it has.
    older = check_month(_build("2026-02", "2026-03"), {}, today)
    assert older is not None and older.month == "2026-03"
    assert check_month(_build(), {}, today) is None


def _days(first: dt.date, last: dt.date) -> list[dt.date]:
    return [first + dt.timedelta(days=i) for i in range((last - first).days + 1)]


NOVEMBER = _days(dt.date(2026, 11, 1), dt.date(2026, 11, 30))


def test_a_shop_that_rests_on_sundays_has_no_quiet_days() -> None:
    assert quiet_days([day for day in NOVEMBER if day.weekday() != 6]) == []


def test_days_the_shop_usually_opens_are_missed() -> None:
    hole = _days(dt.date(2026, 11, 9), dt.date(2026, 11, 22))
    open_days = [day for day in NOVEMBER if day.weekday() != 6 and day not in hole]
    # Two whole weeks out of one month, and the Sundays in between are not counted.
    assert quiet_days(open_days) == [day for day in hole if day.weekday() != 6]


def test_nothing_is_missed_before_the_first_sale_or_after_the_last() -> None:
    assert quiet_days(_days(dt.date(2026, 11, 10), dt.date(2026, 11, 20))) == []
    assert quiet_days([]) == []


def test_a_date_typed_in_the_future_leaves_no_quiet_days(container: Container) -> None:
    today = local_day()
    last = today.replace(day=monthrange(today.year, today.month)[1])
    days = {*_days(today.replace(day=1), today), last}
    rows = "".join(f"{day:%d/%m/%Y},F{day.day},10\n" for day in sorted(days))
    _publish(container, "acme", "mes.csv", f"Fecha,Factura,Total\n{rows}".encode())
    assert _check(container).quiet_days == []


def test_models_saved_before_this_version_are_read(container: Container) -> None:
    old = _build("2026-11").model_dump(mode="json", exclude={"returns", "quiet_days"})
    build = GoldBuildInfo.model_validate(old)
    check = check_month(build, {"2026-11": 105}, dt.date(2026, 12, 5))
    assert check is not None and check.reason == ControlReason.MISSING
