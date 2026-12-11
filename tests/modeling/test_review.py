"""Review of every table at once, and the single "apply"."""

import datetime as dt
from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.modeling.gold_models import RelationRequest
from dataguia.modeling.review_models import ApplyResult, Review
from dataguia.settings import Settings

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
