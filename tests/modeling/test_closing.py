"""Month close: the new file goes through the remembered rules on its own, and only what
truly needs a person is left. Each close is timed in the audit log."""

import datetime as dt
from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.modeling.closing import PendingKind
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.settings import Settings


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _sales(month: int, city: str = "David") -> bytes:
    rows = "".join(f"{day:02d}/{month:02d}/2026,A1,{city},10\n" for day in range(1, 29))
    # The same row twice: a duplicate the owner wants removed every month.
    return f"Fecha,SKU,Ciudad,Total\n{rows}01/{month:02d}/2026,A1,{city},10\n".encode()


def _with_tax(month: int) -> bytes:
    """A register without a subtotal: each total already carries its ITBMS."""
    rows = "".join(
        f"{day:02d}/{month:02d}/2026,F{month}-{day},10.00,0.70,10.70\n" for day in range(1, 29)
    )
    return f"Fecha,Factura,Precio,ITBMS,Total\n{rows}".encode()


def _first_month(container: Container, content: bytes | None = None) -> None:
    """The first month by hand, remembering every answer that can be remembered."""
    for table in container.uploads.load("acme", "ana", "enero.csv", content or _sales(1)).tables:
        for card in container.cleaning.diagnose("acme", table.id).cards:
            option = card.finding.default_option or next(iter(card.finding.options), None)
            if option:
                request = DecisionRequest(
                    action=Action.EDIT, option_id=option.id, remember=option.reusable
                )
                container.cleaning.decide("acme", "ana", table.id, card.finding.id, request)
    review = container.review.review("acme")
    container.review.apply("acme", "ana", None, review.token)


def _actions(container: Container) -> list[str]:
    return [entry.action for entry in container.audit.list("acme")]


def test_a_month_like_the_last_one_closes_by_itself(container: Container) -> None:
    _first_month(container)
    container.uploads.load("acme", "ana", "febrero.csv", _sales(2))

    result = container.closing.close("acme", "ana")

    assert result.closed
    assert result.pending == []
    assert result.from_rules >= 1
    status = container.gold.status("acme")
    assert status.current is not None and not status.outdated
    assert max(status.current.by_month) == "2026-02"
    # Each month has 28 days at 10; the duplicate row was removed by the rule.
    assert status.current.by_month["2026-02"]["net_sales"] == 280
    actions = _actions(container)
    assert actions[-1] == "month_close_finished"
    assert actions.index("month_close_started") < len(actions) - 1 - actions[::-1].index("applied")
    assert result.minutes is not None and result.minutes >= 0
    assert result.finished_at is not None and result.finished_at >= result.started_at


def test_the_answer_about_the_tax_holds_for_the_next_month(container: Container) -> None:
    _first_month(container, _with_tax(1))
    container.uploads.load("acme", "ana", "febrero.csv", _with_tax(2))

    result = container.closing.close("acme", "ana")

    assert (result.closed, result.pending) == (True, [])
    current = container.gold.status("acme").current
    assert current is not None
    # 28 sales at 10.00 each month: the 0.70 of each one is not a sale.
    assert {month: values["net_sales"] for month, values in current.by_month.items()} == {
        "2026-01": 280,
        "2026-02": 280,
    }


@pytest.mark.parametrize(
    ("invoices", "net_sales"),
    [
        # Two invoices of rice and soap show nothing on their own: the answer decides.
        (["0.21,18.21", "0.35,29.35"], 47),
        # The register was changed and its total comes before the tax: that month is left alone.
        (["0.70,10.00", "1.40,20.00"], 30),
    ],
    ids=["shows nothing", "says the opposite"],
)
def test_that_answer_holds_unless_the_rows_say_the_opposite(
    container: Container, invoices: list[str], net_sales: float
) -> None:
    def month(number: int, rows: list[str]) -> bytes:
        lines = "".join(
            f"{28 - n}/{number:02d}/2026,F{number}-{n},{row}\n" for n, row in enumerate(rows)
        )
        return f"Fecha,Factura,ITBMS,Total\n{lines}".encode()

    _first_month(container, month(1, ["0.70,10.70"] * 16))
    container.uploads.load("acme", "ana", "febrero.csv", month(2, invoices))
    assert container.closing.close("acme", "ana").closed
    current = container.gold.status("acme").current
    assert current is not None
    assert current.by_month["2026-02"]["net_sales"] == net_sales


def test_something_new_waits_for_a_person_and_nothing_changes(container: Container) -> None:
    _first_month(container)
    before = container.gold.status("acme").current
    # Spelled two ways: a new question nobody has answered yet.
    container.uploads.load(
        "acme", "ana", "febrero.csv", _sales(2).replace(b"David,10\n", b"DAVID ,10\n", 3)
    )

    result = container.closing.close("acme", "ana")

    assert not result.closed
    assert result.pending
    assert result.finished_at is None
    # Nothing was applied: the published model is still January's.
    assert container.gold.status("acme").current == before
    assert "month_close_finished" not in _actions(container)


def test_the_close_ends_when_the_person_applies(container: Container) -> None:
    _first_month(container)
    container.uploads.load(
        "acme", "ana", "febrero.csv", _sales(2).replace(b"David,10\n", b"DAVID ,10\n", 3)
    )
    started = container.closing.close("acme", "ana")
    assert not started.closed

    for table in container.review.review("acme").tables:
        for card in table.cards:
            if card.decision is None and card.finding.options:
                request = DecisionRequest(action=Action.IGNORE)
                container.cleaning.decide("acme", "ana", table.table_id, card.finding.id, request)
    review = container.review.review("acme")
    result = container.review.apply("acme", "ana", None, review.token)
    finished = container.closing.finish("acme", "ana", result.model)

    assert finished is not None and finished.closed
    assert finished.started_at == started.started_at
    # Once, not again on every later apply.
    assert container.closing.finish("acme", "ana", result.model) is None
    assert _actions(container).count("month_close_started") == 1
    assert _actions(container).count("month_close_finished") == 1


def test_a_second_try_keeps_the_first_start(container: Container) -> None:
    _first_month(container)
    container.uploads.load(
        "acme", "ana", "febrero.csv", _sales(2).replace(b"David,10\n", b"DAVID ,10\n", 3)
    )
    first = container.closing.close("acme", "ana")
    second = container.closing.close("acme", "ana")
    assert second.started_at == first.started_at
    assert _actions(container).count("month_close_started") == 1


def test_a_finish_without_a_close_records_nothing(container: Container) -> None:
    _first_month(container)
    assert container.closing.finish("acme", "ana", container.gold.status("acme")) is None
    assert "month_close_finished" not in _actions(container)


def test_overlapping_days_are_a_question(container: Container) -> None:
    _first_month(container)
    container.uploads.load("acme", "ana", "enero_corregido.csv", _sales(1))
    result = container.closing.close("acme", "ana")
    assert not result.closed
    assert PendingKind.MONTHS in {item.kind for item in result.pending}


def test_the_last_close_is_measured(container: Container) -> None:
    _first_month(container)
    container.uploads.load("acme", "ana", "febrero.csv", _sales(2))
    result = container.closing.close("acme", "ana")
    assert container.closing.last_minutes() == {"acme": result.minutes}


def test_the_minutes_count_from_start_to_finish(container: Container) -> None:
    from dataguia.modeling.closing import minutes_between

    start = dt.datetime(2026, 12, 1, 9, 0, tzinfo=dt.UTC)
    assert minutes_between(start, start + dt.timedelta(minutes=42, seconds=30)) == 42.5


def test_a_client_without_files_has_nothing_to_apply(container: Container) -> None:
    result = container.closing.close("acme", "ana")
    assert not result.closed
    assert [item.kind for item in result.pending] == [PendingKind.BLOCKED]
    assert _actions(container) == ["month_close_started"]
