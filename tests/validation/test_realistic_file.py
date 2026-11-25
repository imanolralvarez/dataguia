"""A workbook with the mess real shops have."""

from pathlib import Path

from dataguia.container import Container
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.profiling.table_kind import TableKind
from dataguia.settings import Settings
from dataguia.validation import FindingCode


def test_totals_do_not_double_the_sales(tmp_path: Path, fixtures_dir: Path) -> None:
    container = Container(Settings(data_dir=tmp_path))
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    sales, stock = container.uploads.load("acme", "ana", "abarroteria.xlsx", content).tables
    diagnosis = container.cleaning.diagnose("acme", sales.id)
    assert diagnosis.kind == TableKind.SALES
    # Selling 12 coffees is normal; a total that doesn't add up isn't.
    unusual = [c.finding for c in diagnosis.cards if c.finding.code is FindingCode.NUMBER_OUTLIER]
    assert [(f.columns, [e.value for e in f.examples]) for f in unusual] == [(["total"], ["63"])]
    wanted = {FindingCode.TOTAL_ROWS, FindingCode.DUPLICATE_ROWS, FindingCode.TYPE_CONVERSION}
    for card in diagnosis.cards:
        if card.finding.code in wanted:
            request = DecisionRequest(action=Action.ACCEPT)
            container.cleaning.decide("acme", "ana", sales.id, card.finding.id, request)
    container.cleaning.build_silver("acme", "ana", sales.id)
    with container.workspace("acme").connect() as con:
        numbers = "count(*), round(sum(total), 2), sum(cant * precio_unit)"
        query = f"SELECT {numbers} FROM silver.{sales.name}"
        ((rows, total, recomputed),) = con.execute(query).fetchall()
    assert rows == 184
    # The only difference left is the wrong total on purpose: 63.00 instead of 6.30.
    assert round(total - recomputed, 2) == 56.7

    relations = container.advisor.advise("acme").relations
    pairs = {(r.left_column, r.right_column): r for r in relations}
    # The product's name also connects both tables; the code is the one that lost its zeros.
    assert set(pairs) == {("cod_art", "sku"), ("descripcion", "producto")}
    relation = pairs["cod_art", "sku"]
    assert relation.zeros_differ
    assert relation.match_ratio == 1.0
    assert container.cleaning.diagnose("acme", stock.id).kind == TableKind.INVENTORY
