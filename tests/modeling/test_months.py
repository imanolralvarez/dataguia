"""Month after month: the loads of the same source join in the model."""

import csv
import datetime as dt
from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.modeling.gold_models import MonthRequest
from dataguia.settings import Settings
from dataguia.storage.metadata import NotFoundError
from tests.modeling.test_gold import STOCK, _clean, _confirm, _metric, _query


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _sales(month: int, days: range, total: str = "10", extra: str = "") -> bytes:
    header = "Fecha,SKU,Total" + (",Vendedor" if extra else "")
    rows = "".join(
        f"{day:02d}/{month:02d}/2026,A1,{total}" + (f",{extra}" if extra else "") + "\n"
        for day in days
    )
    return f"{header}\n{rows}".encode()


def test_two_months_join(container: Container) -> None:
    _clean(container, "enero.csv", _sales(1, range(1, 32)))
    _clean(container, "febrero.csv", _sales(2, range(1, 29)))
    status = container.gold.build("acme", "ana")
    assert status.build is not None and status.build.published
    assert _metric(status, "net_sales") == 590
    assert _query(container, "SELECT COUNT(*) FROM gold.fact_sales") == [(59,)]
    assert [len(names) for names in status.months.values()] == [2]
    assert not status.overlaps
    # The last two months, with every number the report compares.
    assert status.build is not None
    by_month = status.build.by_month
    assert {month: values["net_sales"] for month, values in by_month.items()} == {
        "2026-01": 310,
        "2026-02": 280,
    }


def test_a_month_without_a_clean_version_waits(container: Container) -> None:
    _clean(container, "enero.csv", _sales(1, range(1, 32)))
    container.uploads.load("acme", "ana", "febrero.csv", _sales(2, range(1, 29)))
    status = container.gold.build("acme", "ana")
    assert _metric(status, "net_sales") == 310
    assert "newer_not_clean" in {p.code for p in status.problems}


def test_overlapping_days_are_asked_and_the_new_file_wins_meanwhile(
    container: Container,
) -> None:
    _clean(container, "febrero.csv", _sales(2, range(1, 29)))
    _clean(container, "febrero_corregido.csv", _sales(2, range(15, 29), total="20"))
    status = container.gold.status("acme")
    (overlap,) = status.overlaps
    assert (overlap.first, overlap.last, overlap.add) == (
        dt.date(2026, 2, 15),
        dt.date(2026, 2, 28),
        None,
    )
    built = container.gold.build("acme", "ana")
    # 14 days of the old file at 10, and the 14 corrected days at 20.
    assert _metric(built, "net_sales") == 140 + 280


def test_overlapping_days_can_be_added(container: Container) -> None:
    _clean(container, "febrero.csv", _sales(2, range(1, 29)))
    _clean(container, "febrero_tienda_2.csv", _sales(2, range(15, 29), total="20"))
    (overlap,) = container.gold.status("acme").overlaps
    request = MonthRequest(
        newer_table=overlap.newer_table, older_table=overlap.older_table, add=True
    )
    container.gold.decide_months("acme", "ana", request)
    assert container.gold.status("acme").overlaps[0].add is True
    built = container.gold.build("acme", "ana")
    assert _metric(built, "net_sales") == 280 + 280
    assert "months_decided" in {entry.action for entry in container.audit.list("acme")}


def test_a_decision_needs_a_real_overlap(container: Container) -> None:
    _clean(container, "enero.csv", _sales(1, range(1, 32)))
    request = MonthRequest(newer_table="enero", older_table="otra", add=True)
    with pytest.raises(NotFoundError):
        container.gold.decide_months("acme", "ana", request)


def test_decisions_stay_in_their_company(container: Container) -> None:
    for company in ("acme", "beta"):
        _clean(container, "febrero.csv", _sales(2, range(1, 29)), company=company)
        _clean(container, "corregido.csv", _sales(2, range(15, 29)), company=company)
    (overlap,) = container.gold.status("acme").overlaps
    request = MonthRequest(
        newer_table=overlap.newer_table, older_table=overlap.older_table, add=True
    )
    container.gold.decide_months("acme", "ana", request)
    assert container.gold.status("beta").overlaps[0].add is None


def test_a_renamed_column_is_not_joined_and_says_so(container: Container) -> None:
    _clean(container, "enero.csv", _sales(1, range(1, 32)))
    renamed = _sales(2, range(1, 29)).replace(b"Total", b"Importe", 1)
    _clean(container, "febrero.csv", renamed)
    status = container.gold.build("acme", "ana")
    codes = {(p.code, p.column) for p in status.problems}
    assert ("month_not_joined", "") in codes
    assert ("column_gone", "Total") in codes
    assert ("column_new", "Importe") in codes
    assert _metric(status, "net_sales") == 280


def test_a_new_column_joins_and_is_told(container: Container) -> None:
    _clean(container, "enero.csv", _sales(1, range(1, 32)))
    _clean(container, "febrero.csv", _sales(2, range(1, 29), extra="Rosa"))
    status = container.gold.build("acme", "ana")
    assert ("column_new", "Vendedor") in {(p.code, p.column) for p in status.problems}
    assert _metric(status, "net_sales") == 590


def test_a_confirmed_connection_is_kept_for_the_next_month(container: Container) -> None:
    _clean(container, "enero.csv", _sales(1, range(1, 32)))
    _clean(container, "inventario.csv", STOCK.encode())
    _confirm(container)
    _clean(container, "febrero.csv", _sales(2, range(1, 29)))
    status = container.gold.status("acme")
    assert [item.accepted for item in status.relations] == [True]
    assert "relation_pending" not in {p.code for p in status.problems}


def test_older_months_are_not_called_unused(container: Container) -> None:
    _clean(container, "enero.csv", _sales(1, range(1, 32)))
    _clean(container, "febrero.csv", _sales(2, range(1, 29)))
    assert container.review.review("acme").unused_tables == []


def test_a_changed_decision_in_an_old_month_is_applied_again(container: Container) -> None:
    (january,) = _clean(container, "enero.csv", _sales(1, range(1, 32)))
    _clean(container, "febrero.csv", _sales(2, range(1, 29)))
    card = next(c for c in container.cleaning.diagnose("acme", january).cards if c.decision)
    container.cleaning.undo("acme", "ana", january, card.finding.id)
    assert "silver_outdated" in {p.code for p in container.gold.status("acme").problems}
    review = container.review.review("acme")
    result = container.review.apply("acme", "ana", None, review.token)
    assert not any(p.blocking for p in result.model.problems)


def test_months_come_back_from_a_backup(container: Container, tmp_path: Path) -> None:
    _clean(container, "febrero.csv", _sales(2, range(1, 29)))
    _clean(container, "corregido.csv", _sales(2, range(15, 29)))
    (overlap,) = container.gold.status("acme").overlaps
    request = MonthRequest(
        newer_table=overlap.newer_table, older_table=overlap.older_table, add=True
    )
    container.gold.decide_months("acme", "ana", request)
    content = container.backup.build("acme", "ana")
    other = Container(Settings(data_dir=tmp_path / "otra"))
    other.backup.restore("acme", "ana", content)
    assert other.gold.status("acme").overlaps[0].add is True


def _total(path: Path, before_day: int | None = None) -> float:
    """Sum of the Total column, read with the standard library as an outside check."""
    with path.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return sum(
        float(row["Total"])
        for row in rows
        if before_day is None or int(row["Fecha"][:2]) < before_day
    )


def test_three_months_and_a_correction(container: Container, fixtures_dir: Path) -> None:
    """The files of tests/fixtures/meses, in the order a client sends them."""
    folder = fixtures_dir / "meses"
    names = [
        "ventas_enero.csv",
        "ventas_febrero.csv",
        "ventas_febrero_corregido.csv",
        "ventas_marzo_con_vendedor.csv",
    ]
    for name in names:
        _clean(container, name, (folder / name).read_bytes())
    status = container.gold.build("acme", "ana")
    expected = (
        _total(folder / names[0])
        + _total(folder / names[1], before_day=15)
        + _total(folder / names[2])
        + _total(folder / names[3])
    )
    assert _metric(status, "net_sales") == pytest.approx(expected)
    assert [len(tables) for tables in status.months.values()] == [4]
    assert [(o.first, o.last) for o in status.overlaps] == [
        (dt.date(2026, 2, 15), dt.date(2026, 2, 28))
    ]
    assert ("column_new", "Vendedor") in {(p.code, p.column) for p in status.problems}


def test_months_uploaded_together_are_all_reviewed(container: Container) -> None:
    """January and February uploaded before applying: both must reach «Revisa»."""
    container.uploads.load("acme", "ana", "enero.csv", _sales(1, range(1, 32)))
    container.uploads.load("acme", "ana", "febrero.csv", _sales(2, range(1, 29)))
    names = {table.table_name for table in container.review.review("acme").tables}
    assert names == {"enero", "febrero"}
