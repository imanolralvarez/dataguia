"""Review of every table at once, and the single "apply"."""

import datetime as dt
from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.modeling.decisions import Action, Card, DecisionRequest, safe_cards
from dataguia.modeling.gold_models import RelationRequest, is_sure
from dataguia.modeling.review_models import ApplyResult, Review, ReviewChangedError
from dataguia.settings import Settings
from dataguia.validation import FindingCode, FixId

SALES = b"Fecha,SKU,Cantidad,Total\n15/03/2026,A1,1,5.00\n16/03/2026,A2,2,6.50\n"
STOCK = b"SKU,Producto,Existencias\nA1,Arroz,10\nA2,Aceite,20\n"
NOTES = b"Idea,Detalle\nuno,x\ndos,y\n"


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _load(container: Container, name: str, content: bytes, company: str = "acme") -> str:
    return container.uploads.load(company, "ana", name, content).tables[0].id


def _accept_all(container: Container, company: str = "acme") -> None:
    for table in container.review.review(company).tables:
        for card in table.cards:
            if card.finding.default_option:
                request = DecisionRequest(action=Action.ACCEPT)
                container.cleaning.decide(company, "ana", table.table_id, card.finding.id, request)


def _answer(container: Container, review: Review, company: str = "acme") -> None:
    for item in review.relations:
        fields = item.relation.model_dump(include=set(RelationRequest.model_fields))
        request = RelationRequest(**fields, accepted=True)
        container.gold.decide_relation(company, "ana", request)


def _apply(container: Container, day: dt.date | None = None, company: str = "acme") -> ApplyResult:
    return container.review.apply(company, "ana", day, container.review.review(company).token)


def _names(review: Review) -> set[str]:
    return {table.table_name for table in review.tables}


def test_empty_company(container: Container) -> None:
    review = container.review.review("acme")
    assert review.tables == []
    assert not review.applied


def test_connections_are_asked_before_cleaning(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _load(container, "inventario.csv", STOCK)
    review = container.review.review("acme")
    ((left, right),) = [(i.relation.left_column, i.relation.right_column) for i in review.relations]
    assert (left, right) == ("sku", "sku")
    assert review.relations[0].accepted is None
    assert review.stock_table == "inventario"
    _answer(container, review)
    assert container.review.review("acme").relations[0].accepted is True


def test_every_month_of_sales_but_only_the_newest_stock_is_reviewed(
    container: Container,
) -> None:
    _load(container, "enero.csv", SALES)
    _load(container, "notas.csv", NOTES)
    _load(container, "inventario_viejo.csv", STOCK)
    _load(container, "inventario.csv", STOCK)
    _load(container, "febrero.csv", SALES)
    assert _names(container.review.review("acme")) == {"inventario", "enero", "febrero"}


def _tax_cards(container: Container) -> list[tuple[str, Card]]:
    """Three months whose totals carry the ITBMS, from the oldest to the newest."""
    if not container.uploads.list_tables("acme"):
        for month in (1, 2, 3):
            sales = f"Fecha,Factura,ITBMS,Total\n15/0{month}/2026,F{month},0.70,10.70\n"
            _load(container, f"mes_{month}.csv", sales.encode())
    return [
        (table.table_id, card)
        for table in container.review.review("acme").tables
        for card in table.cards
        if card.finding.code is FindingCode.TAX_IN_TOTAL
    ]


TAKE_OUT = DecisionRequest(action=Action.EDIT, option_id=FixId.TAKE_OUT_TAX)


def test_what_a_column_means_is_asked_once_for_every_month(container: Container) -> None:
    cards = _tax_cards(container)
    # Only the newest month asks: the others wait for its answer.
    assert [card.settled for _, card in cards] == [True, True, False]
    table, card = cards[-1]
    container.cleaning.decide("acme", "ana", table, card.finding.id, TAKE_OUT)
    cards = _tax_cards(container)
    assert all(card.decision for _, card in cards)
    # The answer shows once too.
    assert [card.settled for _, card in cards] == [True, True, False]


def test_changing_that_answer_in_one_month_changes_it_in_all(container: Container) -> None:
    (january, card), _, (march, _) = _tax_cards(container)
    container.cleaning.decide("acme", "ana", january, card.finding.id, TAKE_OUT)
    container.cleaning.undo("acme", "ana", march, card.finding.id)
    assert not any(card.decision for _, card in _tax_cards(container))
    assert container.cleaning.list_rules("acme") == []


def test_own_sql_about_the_tax_stays_in_its_file(container: Container) -> None:
    (january, card), *_ = _tax_cards(container)
    own = DecisionRequest(action=Action.EDIT, sql="UPDATE target SET total = 10")
    container.cleaning.decide("acme", "ana", january, card.finding.id, own)
    assert [bool(card.decision) for _, card in _tax_cards(container)] == [True, False, False]


def test_tables_of_the_last_file_are_reviewed_even_without_a_kind(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _load(container, "notas.csv", NOTES)
    assert _names(container.review.review("acme")) == {"ventas", "notas"}


def test_nothing_is_created_until_it_is_applied(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _accept_all(container)
    actions = {entry.action for entry in container.audit.list("acme")}
    assert not actions & {"silver_built", "gold_built"}
    assert not container.review.review("acme").applied


def test_apply_cleans_every_table_and_builds_the_model(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _load(container, "inventario.csv", STOCK)
    _accept_all(container)
    _answer(container, container.review.review("acme"))
    day = dt.date(2026, 3, 31)
    result = _apply(container, day)
    assert {summary.table_name for summary in result.tables} == {"ventas", "inventario"}
    assert result.model.problems == []
    current = result.model.current
    assert current is not None
    assert {m.id: m.value for m in current.metrics}["net_sales"] == 11.5
    review = container.review.review("acme")
    assert review.applied
    assert review.stock_date == day


def test_apply_again_only_rebuilds_what_changed(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    table = _load(container, "inventario.csv", STOCK)
    _accept_all(container)
    _apply(container)
    card = next(c for c in container.cleaning.diagnose("acme", table).cards if c.decision)
    container.cleaning.undo("acme", "ana", table, card.finding.id)
    assert not container.review.review("acme").applied
    result = _apply(container)
    assert [summary.table_name for summary in result.tables] == ["inventario"]


def test_apply_without_enough_for_a_model_says_what_is_missing(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    result = _apply(container)
    # Without approving the types, the totals are still text.
    assert {p.code for p in result.model.problems} >= {"needs_number", "needs_date"}
    assert result.model.current is None


def test_a_date_of_another_stock_file_is_not_reused(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _load(container, "inventario.csv", STOCK)
    _accept_all(container)
    _answer(container, container.review.review("acme"))
    _apply(container, dt.date(2026, 3, 31))
    _load(container, "inventario_abril.csv", STOCK)
    assert container.review.review("acme").stock_date is None


def test_companies_never_see_each_other(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _load(container, "inventario.csv", STOCK)
    other = container.review.review("otra")
    assert (other.tables, other.relations, other.stock_table) == ([], [], None)
    assert _apply(container, company="otra").tables == []


def test_realistic_file_asks_one_connection(container: Container, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    container.uploads.load("acme", "ana", "abarroteria.xlsx", content)
    review = container.review.review("acme")
    assert review.unused_tables == []
    assert [(i.relation.left_column, i.relation.right_column) for i in review.relations] == [
        ("cod_art", "sku")
    ]


def test_two_months_of_sales_both_enter(container: Container, tmp_path: Path) -> None:
    """A sheet per month: they join in the model, so none is left out."""
    import openpyxl

    book = openpyxl.Workbook()
    for title in ("Enero", "Febrero"):
        sheet = book.create_sheet(title)
        for line in SALES.decode().splitlines():
            sheet.append(line.split(","))
    book.remove(book.worksheets[0])
    path = tmp_path / "ventas.xlsx"
    book.save(path)
    container.uploads.load("acme", "ana", "ventas.xlsx", path.read_bytes())
    assert container.review.review("acme").unused_tables == []


# ---------------------------------------------------------------- one approval for the safe part


def test_approving_once_takes_only_what_was_listed(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _load(container, "inventario.csv", STOCK)
    review = container.review.review("acme")
    assert is_sure(review.relations[0])
    previewed = container.review.changes("acme", accept_safe=True)
    result = container.review.apply("acme", "ana", None, review.token, accept_safe=True)
    assert result.model.current is not None
    assert [c.changed_rows for c in previewed] == [t.changed_rows for t in result.tables]
    after = container.review.review("acme")
    assert after.applied
    assert after.relations[0].accepted is True
    decided = [c for table in after.tables for c in table.cards if c.decision]
    safe = {c.finding.id for table in review.tables for c in safe_cards(table)}
    assert {c.finding.id for c in decided} == safe
    # Every approval is in the log, like the ones made one by one.
    actions = [entry.action for entry in container.audit.list("acme")]
    assert actions.count("finding_decided") == len(safe)
    assert "relation_decided" in actions


def test_a_safe_fix_left_out_stays_out(container: Container) -> None:
    table = _load(container, "ventas.csv", SALES)
    card = safe_cards(container.cleaning.diagnose("acme", table))[0]
    request = DecisionRequest(action=Action.IGNORE)
    container.cleaning.decide("acme", "ana", table, card.finding.id, request)
    token = container.review.review("acme").token
    container.review.apply("acme", "ana", None, token, accept_safe=True)
    cards = container.cleaning.diagnose("acme", table).cards
    (left,) = [c for c in cards if c.finding.id == card.finding.id]
    assert left.decision is not None
    assert left.decision.action is Action.IGNORE


def test_an_old_screen_approves_nothing(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    token = container.review.review("acme").token
    _load(container, "inventario.csv", STOCK)
    with pytest.raises(ReviewChangedError):
        container.review.apply("acme", "ana", None, token, accept_safe=True)
    assert not any(
        c.decision for table in container.review.review("acme").tables for c in table.cards
    )
