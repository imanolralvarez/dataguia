"""Gold layer: the star model, its quality tests and its metrics."""

import datetime as dt
from pathlib import Path
from typing import Any

import duckdb
import polars as pl
import pytest
from sqlalchemy import select

from dataguia.audit.export import export_sql
from dataguia.container import Container
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.modeling.gold_models import ModelNotReadyError, ModelStatus, RelationRequest
from dataguia.settings import Settings
from dataguia.storage.metadata import GoldBuild
from dataguia.validation import FindingCode

SALES = (
    "Fecha,Factura,SKU,Producto,Cliente,Vendedor,Cantidad,Precio,Total\n"
    "15/03/2026,F1,A1,Arroz,Ana,Rosa,2,1.50,3.00\n"
    "16/03/2026,F1,A2,Aceite,Ana,Rosa,1,4.00,4.00\n"
    "17/03/2026,F2,A9,Café,Luis,Luis,1,5.00,5.00\n"
    "18/03/2026,F3,,Varios,Luis,Rosa,1,2.00,2.00\n"
    "19/03/2026,F4,A1,Arroz,Ana,Rosa,-1,1.50,-1.50\n"
)
STOCK = (
    "SKU,Producto,Existencias,Costo\n"
    "A1,Arroz 5 lb,10,1.00\n"
    "A2,Aceite 1 L,4,3.00\n"
    "A3,Azúcar,7,0.50\n"
)


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _clean(container: Container, name: str, content: bytes, company: str = "acme") -> list[str]:
    """Upload, accept every recommended fix and build silver."""
    ids = []
    for table in container.uploads.load(company, "ana", name, content).tables:
        for card in container.cleaning.diagnose(company, table.id).cards:
            if card.finding.default_option and card.finding.code is not FindingCode.TEXT_SIMILAR:
                request = DecisionRequest(action=Action.ACCEPT)
                container.cleaning.decide(company, "ana", table.id, card.finding.id, request)
        container.cleaning.build_silver(company, "ana", table.id)
        ids.append(table.id)
    return ids


def _confirm(container: Container, *, accepted: bool = True, company: str = "acme") -> None:
    for item in container.gold.status(company).relations:
        r = item.relation
        request = RelationRequest(
            left_table=r.left_table,
            left_column=r.left_column,
            right_table=r.right_table,
            right_column=r.right_column,
            accepted=accepted,
        )
        container.gold.decide_relation(company, "ana", request)


def _ready(container: Container) -> None:
    _clean(container, "ventas.csv", SALES.encode())
    _clean(container, "inventario.csv", STOCK.encode())
    _confirm(container)


def _query(container: Container, sql: str, company: str = "acme") -> list[tuple[Any, ...]]:
    with container.workspace(company).connect() as con:
        return con.execute(sql).fetchall()


def _metric(status: ModelStatus, name: str) -> float | None:
    assert status.build is not None
    return next(m.value for m in status.build.metrics if m.id == name)


# ---------------------------------------------------------------- before building


def test_gold_needs_a_clean_version(container: Container) -> None:
    container.uploads.load("acme", "ana", "ventas.csv", SALES.encode())
    status = container.gold.status("acme")
    assert [p.code for p in status.problems if p.blocking] == ["no_silver"]
    with pytest.raises(ModelNotReadyError):
        container.gold.build("acme", "ana")


def test_gold_needs_numbers(container: Container) -> None:
    table = container.uploads.load("acme", "ana", "ventas.csv", SALES.encode()).tables[0]
    container.cleaning.build_silver("acme", "ana", table.id)
    codes = {p.code for p in container.gold.status("acme").problems if p.blocking}
    assert codes == {"needs_number", "needs_date"}


def test_gold_notices_that_cleaning_decisions_changed(container: Container) -> None:
    (table,) = _clean(container, "ventas.csv", SALES.encode())
    card = next(c for c in container.cleaning.diagnose("acme", table).cards if c.decision)
    container.cleaning.undo("acme", "ana", table, card.finding.id)
    codes = {p.code for p in container.gold.status("acme").problems if p.blocking}
    assert "silver_outdated" in codes


def test_company_without_tables(container: Container) -> None:
    status = container.gold.status("acme")
    assert [p.code for p in status.problems] == ["no_facts"]
    assert status.build is None


def test_relations_are_measured_on_the_clean_version(
    container: Container, fixtures_dir: Path
) -> None:
    """Total rows lower the match in bronze; in silver they are gone."""
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    _clean(container, "abarroteria.xlsx", content)
    ratios = {
        (i.relation.left_column, i.relation.right_column): i.relation.match_ratio
        for i in container.gold.status("acme").relations
    }
    # The product's name matches too, but with a code it would never be used.
    assert ratios == {("cod_art", "sku"): 1.0}


# ---------------------------------------------------------------- the model


def test_star_model(container: Container) -> None:
    _ready(container)
    status = container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    assert status.build is not None
    assert status.build.published
    assert set(status.build.tables) == {
        "fact_sales",
        "fact_stock",
        "dim_product",
        "dim_customer",
        "dim_seller",
        "dim_date",
    }
    assert _query(
        container, "SELECT product_key, name, in_catalog FROM gold.dim_product ORDER BY 1"
    ) == [
        ("?", None, False),
        ("A1", "Arroz 5 lb", True),
        ("A2", "Aceite 1 L", True),
        ("A3", "Azúcar", True),
        ("A9", "Café", False),
    ]
    assert _query(container, "SELECT DISTINCT stock_date FROM gold.fact_stock") == [
        (dt.date(2026, 3, 31),)
    ]
    assert _query(container, "SELECT count(*), min(date), max(date) FROM gold.dim_date") == [
        (17, dt.date(2026, 3, 15), dt.date(2026, 3, 31))
    ]


def test_upload_day_is_the_business_day(container: Container) -> None:
    """Uploaded at 23:30 in Panama: for the business it's still that day, not UTC's next."""
    from sqlalchemy import update

    from dataguia.storage.metadata import BronzeTable

    _ready(container)
    with container.sessions.begin() as session:
        session.execute(
            update(BronzeTable).values(created_at=dt.datetime(2026, 11, 29, 4, 30, tzinfo=dt.UTC))
        )
    status = container.gold.build("acme", "ana")
    assert status.current is not None
    assert status.current.stock_date == dt.date(2026, 11, 28)


def test_every_fact_finds_its_dimension(container: Container) -> None:
    _ready(container)
    container.gold.build("acme", "ana")
    for dimension, key in (("product", "product_key"), ("customer", "customer_key")):
        orphans = _query(
            container,
            f"SELECT count(*) FROM gold.fact_sales f LEFT JOIN gold.dim_{dimension} d "
            f"ON f.{key} = d.{key} WHERE d.{key} IS NULL",
        )
        assert orphans == [(0,)]


def test_totals_never_change(container: Container) -> None:
    _ready(container)
    container.gold.build("acme", "ana")
    joined = _query(
        container,
        "SELECT count(*), sum(total) FROM gold.fact_sales JOIN gold.dim_product "
        "USING (product_key) JOIN gold.dim_customer USING (customer_key)",
    )
    assert joined == [(5, 12.5)]


def test_realistic_shop_matches_silver(container: Container, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    _clean(container, "abarroteria.xlsx", content)
    _confirm(container)
    status = container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    assert _metric(status, "net_sales") == 2092.2
    assert _query(container, "SELECT count(*) FROM gold.dim_product WHERE in_catalog") == [(8,)]
    # The inventory lost the zeros; the code keeps them and both tables meet.
    assert _query(container, "SELECT code FROM gold.dim_product WHERE name LIKE 'Arroz%'") == [
        ("00123",)
    ]
    sold = _query(
        container,
        "SELECT count(DISTINCT f.product_key) FROM gold.fact_sales f "
        "JOIN gold.fact_stock s USING (product_key)",
    )
    assert sold == [(8,)]


def test_bronze_and_silver_never_change(container: Container) -> None:
    _ready(container)
    tables = ["bronze.ventas", "silver.ventas", "bronze.inventario", "silver.inventario"]
    before = [_query(container, f"SELECT * FROM {t} ORDER BY _dg_row") for t in tables]
    container.gold.build("acme", "ana")
    assert [_query(container, f"SELECT * FROM {t} ORDER BY _dg_row") for t in tables] == before


def test_unconfirmed_relation_leaves_stock_out_and_says_so(container: Container) -> None:
    _clean(container, "ventas.csv", SALES.encode())
    _clean(container, "inventario.csv", STOCK.encode())
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert "fact_stock" not in status.build.tables
    assert "relation_pending" in {p.code for p in status.problems}
    assert _metric(status, "net_sales") == 12.5


def test_rejected_relation_is_respected(container: Container) -> None:
    _clean(container, "ventas.csv", SALES.encode())
    _clean(container, "inventario.csv", STOCK.encode())
    _confirm(container, accepted=False)
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert "fact_stock" not in status.build.tables
    assert "relation_pending" not in {p.code for p in status.problems}


def test_stripping_zeros_never_merges_different_codes(container: Container) -> None:
    sales = "Fecha,SKU,Total\n15/03/2026,012,5\n16/03/2026,0012,6\n17/03/2026,013,1\n"
    stock = "SKU,Existencias\n12,5\n13,6\n"
    _clean(container, "ventas.csv", sales.encode())
    _clean(container, "inventario.csv", stock.encode())
    _confirm(container)
    status = container.gold.status("acme")
    assert "zeros_collide" in {p.code for p in status.problems}
    built = container.gold.build("acme", "ana").build
    assert built is not None
    assert "fact_stock" not in built.tables


@pytest.mark.parametrize(
    ("second_name", "joined"),
    [("Martillo", True), ("martillo ", True), ("Destornillador", False)],
)
def test_codes_that_lost_zeros_join_when_they_name_the_same_product(
    container: Container, second_name: str, joined: bool
) -> None:
    """Excel turned some '00123' into 123: with the same product name, it is one code."""
    sales = (
        "Fecha,Código,Artículo,Total\n"
        "15/03/2026,00123,Martillo,5\n"
        f"16/03/2026,123,{second_name},6\n"
        "17/03/2026,00145,Clavos,1\n"
    )
    stock = "Código,Artículo,Existencias\n00123,Martillo,5\n00145,Clavos,6\n"
    _clean(container, "ventas.csv", sales.encode())
    _clean(container, "inventario.csv", stock.encode())
    _confirm(container)
    status = container.gold.status("acme")
    assert ("zeros_collide" in {p.code for p in status.problems}) is not joined
    built = container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31)).build
    assert built is not None
    assert ("fact_stock" in built.tables) is joined


def test_inventory_alone_is_enough(container: Container) -> None:
    _clean(container, "inventario.csv", STOCK.encode())
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert set(status.build.tables) == {"fact_stock", "dim_product", "dim_date"}
    assert _metric(status, "stock_units") == 21


def test_services_without_a_total_sell_at_their_price(container: Container) -> None:
    # A beauty salon: one service per row, a price and no quantity or total.
    csv = (
        "Fecha,Servicio,Estilista,Precio\n"
        "15/03/2026,Corte dama,Kathy,15\n16/03/2026,Tinte,Rosa,45\n17/03/2026,Manicure,Kathy,12\n"
    )
    _clean(container, "citas.csv", csv.encode())
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert {"dim_product", "dim_seller"} <= set(status.build.tables)
    assert _metric(status, "net_sales") == 72


def test_tips_are_not_sales(container: Container) -> None:
    # A restaurant: the total has the dish, the ITBMS and the tip. The last row's total
    # leaves the tip out, so nothing is taken from it.
    csv = (
        "Fecha,Plato,Mesero,Cant,Precio,ITBMS,Propina,Total\n"
        "15/03/2026,Sancocho,Ana,2,5.00,0.70,1.00,11.70\n"
        "16/03/2026,Corvina,Luis,1,9.75,0.68,0.98,11.41\n"
        "17/03/2026,Sancocho,Ana,1,5.00,0.35,0.50,5.35\n"
    )
    _clean(container, "ventas.csv", csv.encode())
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert _metric(status, "net_sales") == 26.48  # 10.70 + 10.43 + 5.35
    assert _metric(status, "tips") == 2.48
    assert all(t.passed for t in status.build.tests if t.blocking)


def test_who_leaves_no_tip_still_counts(container: Container) -> None:
    # An empty tip used to empty the sale, and the whole model was held back.
    csv = (
        "Fecha,Plato,Mesero,Cant,Precio,ITBMS,Propina,Total\n"
        "15/03/2026,Sancocho,Ana,2,5.00,0.70,1.00,11.70\n"
        "16/03/2026,Corvina,Luis,1,9.75,0.68,,10.43\n"
    )
    _clean(container, "ventas.csv", csv.encode())
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert all(t.passed for t in status.build.tests if t.blocking)
    assert _metric(status, "net_sales") == 21.13  # 10.70 + 10.43
    assert _metric(status, "tips") == 1


def test_the_tip_leaves_a_charged_total_too(container: Container) -> None:
    # Here the ITBMS is taken out first, and what is left is the dish plus the tip.
    csv = (
        "Fecha,Plato,Mesero,Cant,Precio,ITBMS,Propina,Total cobrado\n"
        "15/03/2026,Sancocho,Ana,2,5.00,0.70,1.00,11.70\n"
        "16/03/2026,Corvina,Luis,1,9.75,0.68,0.98,11.41\n"
    )
    _clean(container, "ventas.csv", csv.encode())
    status = container.gold.build("acme", "ana")
    assert _metric(status, "net_sales") == 19.75
    assert _metric(status, "tips") == 1.98


def test_expenses(container: Container) -> None:
    csv = "Fecha,Gasto,Monto\n15/03/2026,Luz,82.40\n16/03/2026,Agua,20.10\n"
    _clean(container, "gastos.csv", csv.encode())
    status = container.gold.build("acme", "ana")
    assert _metric(status, "expenses") == 102.5


def test_reserved_words_as_column_names(container: Container) -> None:
    csv = "Date,Order,Product,Total\n2026-03-15,1,Rice,5\n2026-03-16,2,Oil,6\n"
    _clean(container, "sales.csv", csv.encode())
    assert container.gold.build("acme", "ana").build is not None


# ---------------------------------------------------------------- quality tests


def test_two_tables_are_never_joined_without_permission(container: Container) -> None:
    """The stock name must not reach the model before the user confirms."""
    _clean(container, "ventas.csv", SALES.encode())
    _clean(container, "inventario.csv", STOCK.encode())
    container.gold.build("acme", "ana")
    assert _query(container, "SELECT name FROM gold.dim_product WHERE product_key = 'A1'") == [
        ("Arroz",)
    ]


def _tests(status: ModelStatus) -> dict[str, bool]:
    assert status.build is not None
    return {f"{t.code}:{t.table}.{t.column}": t.passed for t in status.build.tests}


def test_a_good_model_passes_every_blocking_test(container: Container) -> None:
    _ready(container)
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert all(t.passed for t in status.build.tests if t.blocking)
    codes = {t.code for t in status.build.tests}
    assert codes >= {"not_null", "unique", "relationship", "same_rows", "same_total", "fresh"}


def test_a_blocking_failure_is_not_published(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(container)
    container.gold.build("acme", "ana")
    before = _query(container, "SELECT * FROM gold.fact_sales ORDER BY 1")
    star = container.gold.star
    original = star.fact_sales

    def duplicated(*args: Any, **kwargs: Any) -> str:
        sql = original(*args, **kwargs)
        head, _, select = sql.partition(" AS SELECT ")
        return f"{head} AS SELECT {select} UNION ALL SELECT {select}"

    monkeypatch.setattr(star, "fact_sales", duplicated)
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert not status.build.published
    # The good model is still there, and so are its numbers.
    assert status.current is not None
    assert next(m.value for m in status.current.metrics if m.id == "net_sales") == 12.5
    failed = {t.code for t in status.build.tests if t.blocking and not t.passed}
    assert {"same_rows", "same_total"} <= failed
    assert _query(container, "SELECT * FROM gold.fact_sales ORDER BY 1") == before
    names = _query(container, "SELECT table_name FROM duckdb_tables() WHERE schema_name = 'gold'")
    assert not any(name.startswith("_") for (name,) in names)


@pytest.mark.parametrize(
    ("csv", "code"),
    [
        (SALES.replace("15/03/2026,F1", "15/03/2041,F1"), "date_range"),
        (SALES.replace("2,1.50,3.00", "2,1.50,"), "not_null"),
        (SALES.replace("A2,Aceite", "A1,Aceite"), "one_name"),
        (SALES.replace("2026", "2024"), "fresh"),
    ],
)
def test_warnings_do_not_block(container: Container, csv: str, code: str) -> None:
    _clean(container, "ventas.csv", csv.encode())
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert status.build.published
    assert code in {t.code for t in status.build.tests if not t.passed and not t.blocking}


def test_negative_stock_is_a_warning(container: Container) -> None:
    _clean(container, "inventario.csv", STOCK.replace(",10,", ",-10,").encode())
    status = container.gold.build("acme", "ana")
    assert not _tests(status)["non_negative:fact_stock.stock"]


def test_volume_warns_when_half_of_the_rows_disappear(container: Container) -> None:
    rows = "".join(f"{d:02d}/03/2026,A{d},5\n" for d in range(1, 21))
    _clean(container, "ventas.csv", f"Fecha,SKU,Total\n{rows}".encode())
    container.gold.build("acme", "ana")
    # A corrected March that replaces every day of the old one, with far fewer rows.
    days = (1, 5, 10, 15, 20)
    short = "Fecha,SKU,Total\n" + "".join(f"{d:02d}/03/2026,A{d},5\n" for d in days)
    _clean(container, "ventas_marzo_corregido.csv", short.encode())
    status = container.gold.build("acme", "ana")
    assert not _tests(status)["volume:fact_sales.None"]


# ---------------------------------------------------------------- metrics and lineage


def test_metrics(container: Container) -> None:
    _ready(container)
    status = container.gold.build("acme", "ana")
    assert _metric(status, "net_sales") == 12.5
    assert _metric(status, "returns") == -1.5
    assert _metric(status, "units") == 4
    assert _metric(status, "invoices") == 4
    assert _metric(status, "average_ticket") == 3.13
    assert _metric(status, "stock_units") == 21
    # A1: (3.00 - 2x1) + (-1.50 + 1x1); A2: 4 - 3. The rest has no known cost.
    assert _metric(status, "gross_margin") == 1.5


def test_margin_needs_cost(container: Container) -> None:
    _clean(container, "ventas.csv", SALES.encode())
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    assert "gross_margin" not in {m.id for m in status.build.metrics}


def test_margin_says_how_much_of_the_sales_it_covers(container: Container) -> None:
    _ready(container)
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    margin = next(m for m in status.build.metrics if m.id == "gross_margin")
    assert margin.coverage == 0.44


def test_lineage_goes_back_to_the_file(container: Container) -> None:
    _ready(container)
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    total = next(
        c for c in status.build.dictionary if (c.table, c.column) == ("fact_sales", "total")
    )
    assert [(s.file, s.original) for s in total.sources] == [("ventas.csv", "Total")]
    name = next(
        c for c in status.build.dictionary if (c.table, c.column) == ("dim_product", "name")
    )
    assert {s.file for s in name.sources} == {"ventas.csv", "inventario.csv"}
    sales = next(m for m in status.build.metrics if m.id == "net_sales")
    assert sales.columns == ["fact_sales.total"]


def test_every_real_column_is_in_the_dictionary(container: Container) -> None:
    _ready(container)
    status = container.gold.build("acme", "ana")
    assert status.build is not None
    real = _query(
        container,
        "SELECT table_name, column_name FROM duckdb_columns() WHERE schema_name = 'gold'",
    )
    assert set(real) == {(c.table, c.column) for c in status.build.dictionary}


# ---------------------------------------------------------------- state, audit, isolation


def test_status_says_when_gold_is_outdated(container: Container) -> None:
    _ready(container)
    assert not container.gold.build("acme", "ana").outdated
    (table, _) = [t.id for t in container.uploads.list_tables("acme")]
    container.cleaning.build_silver("acme", "ana", table)
    assert container.gold.status("acme").outdated


def test_a_model_saved_without_its_months_asks_to_apply_again(container: Container) -> None:
    """As 0.6.0 did: without this, the review says there is nothing left to apply."""
    _ready(container)
    container.gold.build("acme", "ana")
    with container.sessions.begin() as session:
        saved = session.scalars(select(GoldBuild)).one()
        saved.result = {key: value for key, value in saved.result.items() if key != "by_month"}
    assert container.gold.status("acme").outdated
    assert not container.review.review("acme").applied
    assert not container.gold.build("acme", "ana").outdated


def test_a_model_with_only_stock_has_no_months_to_ask_for(container: Container) -> None:
    _clean(container, "inventario.csv", STOCK.encode())
    status = container.gold.build("acme", "ana")
    assert status.current is not None and not status.current.by_month
    assert not status.outdated


def test_everything_is_in_the_audit_log(container: Container) -> None:
    _ready(container)
    container.gold.build("acme", "ana")
    entries = container.audit.list("acme")
    actions = [e.action for e in entries]
    assert "relation_decided" in actions
    assert actions[-1] == "gold_built"
    steps = [e for e in entries if e.action == "gold_step"]
    assert len(steps) == 5
    assert all(e.sql and e.sql.startswith("CREATE") and "_next" not in e.sql for e in steps)


def test_companies_are_isolated(container: Container) -> None:
    _ready(container)
    container.gold.build("acme", "ana")
    other = container.gold.status("otra")
    assert other.build is None
    assert other.relations == []
    request = RelationRequest(
        left_table="ventas",
        left_column="sku",
        right_table="inventario",
        right_column="sku",
        accepted=True,
    )
    with pytest.raises(LookupError):
        container.gold.decide_relation("otra", "eva", request)


def test_exported_script_rebuilds_gold(container: Container) -> None:
    _ready(container)
    container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    script = export_sql(container.audit.list("acme"))
    con = duckdb.connect()
    con.execute("CREATE SCHEMA bronze; CREATE SCHEMA silver; CREATE SCHEMA gold")
    for table in ("ventas", "inventario"):
        with container.workspace("acme").connect() as source:
            result = source.execute(f"SELECT * FROM bronze.{table}")
            names = [column[0] for column in result.description]
            frame = pl.DataFrame(result.fetchall(), schema=names, orient="row")
        con.register("frame", frame)
        con.execute(f"CREATE TABLE bronze.{table} AS SELECT * FROM frame")
        con.unregister("frame")
    con.execute(script)
    for table in ("fact_sales", "fact_stock", "dim_product", "dim_customer", "dim_seller"):
        query = f"SELECT * FROM gold.{table} ORDER BY 1"
        assert con.execute(query).fetchall() == _query(container, query)


def test_relations_are_not_measured_again_if_nothing_changed(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(container)
    expected = container.gold.status("acme").relations
    monkeypatch.setattr("dataguia.modeling.gold.find_relations", lambda *_: [])
    assert container.gold.status("acme").relations == expected
    assert container.gold.status("otra").relations == []


def test_full_coverage_is_not_mentioned(container: Container) -> None:
    _clean(container, "ventas.csv", b"Fecha,SKU,Cantidad,Total\n15/03/2026,A1,1,5\n")
    _clean(container, "inventario.csv", STOCK.encode())
    _confirm(container)
    build = container.gold.build("acme", "ana").build
    assert build is not None
    margin = next(m for m in build.metrics if m.id == "gross_margin")
    assert (margin.value, margin.coverage) == (4, None)


# ---------------------------------------------------------------- charts


def _chart(status: ModelStatus, name: str) -> dict[str, float]:
    assert status.current is not None
    chart = next(c for c in status.current.charts if c.id == name)
    return dict(zip(chart.labels, chart.values, strict=True))


def test_charts_come_with_the_model(container: Container) -> None:
    _ready(container)
    container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    status = container.gold.status("acme")
    # Every chart adds up to the same net sales: one number, one meaning.
    assert _chart(status, "sales_by_month") == {"2026-03": 12.5}
    # The data ends on March 19: the month is unfinished, and the screen knows it.
    assert status.current is not None
    months = next(c for c in status.current.charts if c.id == "sales_by_month")
    assert months.last_day == dt.date(2026, 3, 19)
    assert _metric(status, "net_sales") == 12.5
    products = _chart(status, "top_products")
    assert list(products)[0] == "Café"
    assert products["Arroz 5 lb"] == 1.5
    assert sum(products.values()) == 12.5
    assert _chart(status, "sales_by_seller") == {"Rosa": 7.5, "Luis": 5.0}
    chart = status.current.charts[0] if status.current else None
    assert chart is not None and chart.sql.startswith("SELECT")


def test_a_chart_needs_its_columns(container: Container) -> None:
    _clean(container, "inventario.csv", STOCK.encode())
    container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    status = container.gold.status("acme")
    assert status.current is not None
    assert {c.id for c in status.current.charts} <= {"stock_by_product"}


def test_sales_in_the_future_are_left_out_of_the_months_and_said(container: Container) -> None:
    """A year typed wrong (2099) would stretch the chart decades and hide the real trend."""
    future = SALES + "15/03/2099,F5,A2,Aceite,Ana,Rosa,1,4.00,4.00\n"
    _clean(container, "ventas.csv", future.encode())
    _clean(container, "inventario.csv", STOCK.encode())
    _confirm(container)
    container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    status = container.gold.status("acme")
    assert status.current is not None
    chart = next(c for c in status.current.charts if c.id == "sales_by_month")
    assert chart.labels == ["2026-03"]
    assert chart.left_out == 4.0
    assert next(c for c in status.current.charts if c.id == "top_products").left_out is None


def test_what_runs_out_first_and_money_sitting_still(container: Container) -> None:
    """Days of stock at the pace of the last 30 days, and stock nobody bought in them."""
    _ready(container)
    container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    status = container.gold.status("acme")
    # Aceite: 4 in stock, 1 sold in 30 days. Arroz: 10 in stock, 2 sold (the return
    # doesn't count as a sale).
    assert _chart(status, "days_of_stock") == {"Aceite 1 L": 120.0, "Arroz 5 lb": 150.0}
    # Azúcar didn't sell: 7 units at B/. 0.50 are money sitting still.
    assert _chart(status, "idle_stock") == {"Azúcar": 3.5}


def test_a_chart_that_fails_never_stops_the_numbers(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataguia.modeling import charts, gold

    broken = charts.Chart(
        "top_products",
        "bar",
        money=True,
        columns=("fact_sales.total",),
        query="SELECT no_such_column AS label, 1 AS value FROM {fact}",
    )
    monkeypatch.setattr(gold, "CHARTS", (broken, *charts.CHARTS[:1]))
    _ready(container)
    status = container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    assert status.current is not None
    assert [c.id for c in status.current.charts] == ["sales_by_month"]
