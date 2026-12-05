"""Apply: what was seen is what is approved, all or nothing, and it can be undone."""

import datetime as dt
from pathlib import Path

import pytest

from dataguia.audit.export import export_sql
from dataguia.container import Container
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.modeling.gold_models import GoldBuildInfo, RelationRequest
from dataguia.modeling.review_models import ApplyResult, NothingToUndoError, ReviewChangedError
from dataguia.settings import Settings
from dataguia.sql_guard import GuardError
from dataguia.validation import FindingCode

SALES = (
    b"Fecha,Factura,SKU,Cantidad,Total\n"
    b"15/03/2026,F1,A1,1,5.00\n16/03/2026,F2,A2,2,6.50\n16/03/2026,F2,A2,2,6.50\n"
)
STOCK = b"SKU,Producto,Existencias\nA1,Arroz,10\nA2,Aceite,20\n"
BROKEN = "UPDATE target SET total = CAST(sku AS INTEGER)"


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _load(container: Container, name: str, content: bytes, company: str = "acme") -> str:
    return container.uploads.load(company, "ana", name, content).tables[0].id


def _decide(
    container: Container,
    table: str,
    code: FindingCode,
    action: Action = Action.ACCEPT,
    sql: str | None = None,
    company: str = "acme",
) -> None:
    for card in container.cleaning.diagnose(company, table).cards:
        if card.finding.code is code:
            request = DecisionRequest(action=action, sql=sql)
            container.cleaning.decide(company, "ana", table, card.finding.id, request)
            return
    raise AssertionError(code)


def _accept_all(container: Container, company: str = "acme") -> None:
    for table in container.review.review(company).tables:
        for card in table.cards:
            if card.finding.default_option:
                request = DecisionRequest(action=Action.ACCEPT)
                container.cleaning.decide(company, "ana", table.table_id, card.finding.id, request)


def _apply(container: Container, day: dt.date | None = None, company: str = "acme") -> ApplyResult:
    token = container.review.review(company).token
    return container.review.apply(company, "ana", day, token)


def _current(container: Container, company: str = "acme") -> GoldBuildInfo | None:
    return container.gold.status(company).current


def _net_sales(container: Container, company: str = "acme") -> float | None:
    current = _current(container, company)
    assert current is not None
    return {m.id: m.value for m in current.metrics}["net_sales"]


def _count(container: Container, table: str, company: str = "acme") -> int:
    with container.workspace(company).connect() as con:
        ((number,),) = con.execute(f"SELECT count(*) FROM {table}").fetchall()
    return int(number)


def _tables(container: Container, company: str = "acme") -> set[tuple[str, str]]:
    query = "SELECT schema_name, table_name FROM duckdb_tables WHERE schema_name <> 'previous'"
    with container.workspace(company).connect() as con:
        return set(con.execute(query).fetchall())


# ---------------------------------------------------------------- what you saw


def test_a_decision_taken_after_looking_stops_it(container: Container) -> None:
    table = _load(container, "ventas.csv", SALES)
    _accept_all(container)
    token = container.review.review("acme").token
    _decide(container, table, FindingCode.DUPLICATE_ROWS, Action.IGNORE)
    with pytest.raises(ReviewChangedError):
        container.review.apply("acme", "ana", None, token)
    assert ("silver", "ventas") not in _tables(container)


def test_a_new_file_stops_it(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _accept_all(container)
    token = container.review.review("acme").token
    _load(container, "inventario.csv", STOCK)
    with pytest.raises(ReviewChangedError):
        container.review.apply("acme", "ana", None, token)


def test_an_answered_connection_changes_what_was_seen(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _load(container, "inventario.csv", STOCK)
    review = container.review.review("acme")
    fields = review.relations[0].relation.model_dump(include=set(RelationRequest.model_fields))
    request = RelationRequest(**fields, accepted=True)
    container.gold.decide_relation("acme", "ana", request)
    assert container.review.review("acme").token != review.token


def test_the_same_review_has_the_same_token(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    assert container.review.review("acme").token == container.review.review("acme").token


# ---------------------------------------------------------------- before and after


def test_changes_are_measured_without_changing_anything(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _accept_all(container)
    before = _tables(container)
    ((change),) = container.review.changes("acme")
    assert (change.table_name, change.deleted_rows, change.emptied_cells) == ("ventas", 1, 0)
    assert _tables(container) == before
    (summary,) = _apply(container).tables
    assert (summary.deleted_rows, summary.changed_rows) == (
        change.deleted_rows,
        change.changed_rows,
    )


# ---------------------------------------------------------------- all or nothing


def test_if_one_table_fails_everything_stays_as_it_was(container: Container) -> None:
    stock = _load(container, "inventario.csv", STOCK)
    sales = _load(container, "ventas.csv", SALES)
    _accept_all(container)
    _apply(container)
    assert _net_sales(container) == 11.5
    _decide(container, stock, FindingCode.TYPE_CONVERSION, Action.IGNORE)
    _decide(container, sales, FindingCode.DUPLICATE_ROWS, Action.EDIT, sql=BROKEN)
    built = container.cleaning.built_signatures("acme")
    rows = _count(container, "silver.ventas")
    with pytest.raises(GuardError):
        _apply(container)
    assert container.cleaning.built_signatures("acme") == built
    assert _count(container, "silver.ventas") == rows
    assert _net_sales(container) == 11.5
    actions = [entry.action for entry in container.audit.list("acme")]
    assert actions[-1] == "apply_failed"


def test_a_failed_first_time_leaves_nothing(container: Container) -> None:
    _load(container, "inventario.csv", STOCK)
    sales = _load(container, "ventas.csv", SALES)
    _accept_all(container)
    _decide(container, sales, FindingCode.DUPLICATE_ROWS, Action.EDIT, sql=BROKEN)
    with pytest.raises(GuardError):
        _apply(container)
    assert {schema for schema, _ in _tables(container)} == {"bronze"}
    assert not container.review.can_undo("acme")


def test_if_the_app_stops_halfway_the_next_apply_starts_clean(container: Container) -> None:
    table = _load(container, "ventas.csv", SALES)
    _accept_all(container)
    _apply(container)
    # As if the app had closed after cleaning and before building the model.
    container.snapshots.take("acme", "ana")
    _decide(container, table, FindingCode.DUPLICATE_ROWS, Action.IGNORE)
    container.cleaning.build_silver("acme", "ana", table)
    assert not container.review.can_undo("acme")
    _apply(container)
    assert _net_sales(container) == 18.0
    container.review.undo("acme", "ana")
    assert _net_sales(container) == 11.5
    assert _count(container, "silver.ventas") == 2


# ---------------------------------------------------------------- undo


def test_undo_of_the_first_time_removes_the_copies_and_keeps_the_file(
    container: Container,
) -> None:
    _load(container, "ventas.csv", SALES)
    _accept_all(container)
    before = _tables(container)
    _apply(container)
    assert container.review.can_undo("acme")
    container.review.undo("acme", "ana")
    assert _tables(container) == before
    assert _current(container) is None
    review = container.review.review("acme")
    # The decisions are kept, so they can be corrected and applied again.
    assert any(card.decision for card in review.tables[0].cards)
    assert not review.applied
    _apply(container)
    assert _net_sales(container) == 11.5


def test_undo_goes_back_to_the_previous_version(container: Container) -> None:
    table = _load(container, "ventas.csv", SALES)
    _accept_all(container)
    _apply(container)
    _decide(container, table, FindingCode.DUPLICATE_ROWS, Action.IGNORE)
    _apply(container)
    assert _net_sales(container) == 18.0
    container.review.undo("acme", "ana")
    assert _net_sales(container) == 11.5
    assert _count(container, "silver.ventas") == 2
    assert _count(container, "gold.fact_sales") == 2
    codes = {p.code for p in container.gold.status("acme").problems}
    assert "silver_outdated" in codes


def test_undo_works_only_once(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _accept_all(container)
    _apply(container)
    container.review.undo("acme", "ana")
    assert not container.review.can_undo("acme")
    with pytest.raises(NothingToUndoError):
        container.review.undo("acme", "ana")


def test_undo_never_overwrites_something_newer(container: Container) -> None:
    table = _load(container, "ventas.csv", SALES)
    _accept_all(container)
    _apply(container)
    container.cleaning.build_silver("acme", "ana", table)
    assert not container.review.can_undo("acme")
    with pytest.raises(NothingToUndoError):
        container.review.undo("acme", "ana")


def test_undo_of_a_company_does_not_touch_another(container: Container) -> None:
    for company in ("acme", "otra"):
        _load(container, "ventas.csv", SALES, company)
        _accept_all(container, company)
        _apply(container, company=company)
    container.review.undo("acme", "ana")
    assert _net_sales(container, "otra") == 11.5
    assert container.review.can_undo("otra")


def test_everything_is_in_the_audit_log_with_its_sql(container: Container) -> None:
    _load(container, "ventas.csv", SALES)
    _accept_all(container)
    _apply(container)
    container.review.undo("acme", "ana")
    entries = {entry.action: entry for entry in container.audit.list("acme")}
    assert entries["applied"].user == "ana"
    assert "DROP TABLE" in (entries["apply_undone"].sql or "")
    assert "DROP TABLE" in export_sql(container.audit.list("acme"))
