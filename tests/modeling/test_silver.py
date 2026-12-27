"""Silver layer: approved fixes only, on a copy, with preview, rules and audit log."""

from pathlib import Path

import duckdb
import pytest

from dataguia.audit.export import export_sql
from dataguia.container import Container
from dataguia.modeling.decisions import Action, DecisionRequest, InvalidDecisionError
from dataguia.settings import Settings
from dataguia.sql_guard import GuardError, GuardErrorCode
from dataguia.validation import Finding, FindingCode, FixId

CSV = (
    "Factura,Fecha,Ciudad,Precio\n"
    "F1,15/03/2026,David ,1.50\n"
    "F2,2026-03-16,DAVID,N/A\n"
    "F3,17/03/2026,David,3.00\n"
    "F4,18/03/2026,Colón,4.00\n"
    + "".join(f"F{i},19/03/2026,Colón,{i}.00\n" for i in range(5, 25))
    + "F3,17/03/2026,David,3.00\n"
)


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _upload(container: Container, csv: str = CSV, company: str = "acme") -> str:
    result = container.uploads.load(company, "ana", "ventas.csv", csv.encode())
    return result.tables[0].id


def _finding(container: Container, table: str, code: FindingCode, column: str = "") -> Finding:
    diagnosis = container.cleaning.diagnose("acme", table)
    return next(
        c.finding
        for c in diagnosis.cards
        if c.finding.code is code and (not column or column in c.finding.columns)
    )


def _accept(
    container: Container,
    table: str,
    code: FindingCode,
    column: str = "",
    *,
    remember: bool = False,
) -> None:
    finding = _finding(container, table, code, column)
    container.cleaning.decide(
        "acme", "ana", table, finding.id, DecisionRequest(action=Action.ACCEPT, remember=remember)
    )


def _silver(container: Container, name: str = "ventas") -> list[tuple[object, ...]]:
    with container.workspace("acme").connect() as con:
        return con.execute(
            f"SELECT * EXCLUDE (_dg_row) FROM silver.{name} ORDER BY _dg_row"
        ).fetchall()


def _bronze(container: Container, name: str = "ventas") -> list[tuple[object, ...]]:
    with container.workspace("acme").connect() as con:
        return con.execute(f"SELECT * FROM bronze.{name} ORDER BY _dg_row").fetchall()


# ---------------------------------------------------------------- nothing without approval


def test_without_decisions_silver_is_identical_to_bronze(container: Container) -> None:
    table = _upload(container)
    summary = container.cleaning.build_silver("acme", "ana", table)
    assert summary.steps == []
    assert summary.score_before == summary.score_after
    assert _silver(container) == [row[1:] for row in _bronze(container)]


def test_only_approved_fixes_are_applied(container: Container) -> None:
    table = _upload(container)
    _accept(container, table, FindingCode.TEXT_WHITESPACE)
    summary = container.cleaning.build_silver("acme", "ana", table)
    assert [(s.code, s.changed_rows) for s in summary.steps] == [(FindingCode.TEXT_WHITESPACE, 1)]
    assert _silver(container)[0] == ("F1", "15/03/2026", "David", "1.50")


def test_bronze_never_changes(container: Container) -> None:
    table = _upload(container)
    before = _bronze(container)
    for code in (
        FindingCode.TEXT_VARIANTS,
        FindingCode.DUPLICATE_ROWS,
        FindingCode.TYPE_CONVERSION,
        FindingCode.DATE_MIXED_FORMATS,
    ):
        _accept(container, table, code)
    container.cleaning.build_silver("acme", "ana", table)
    assert _bronze(container) == before


def test_fixes_run_in_a_safe_order_whatever_the_order_of_approval(container: Container) -> None:
    table = _upload(container)
    _accept(container, table, FindingCode.TYPE_CONVERSION, "precio")
    _accept(container, table, FindingCode.DATE_MIXED_FORMATS)
    _accept(container, table, FindingCode.DUPLICATE_ROWS)
    _accept(container, table, FindingCode.TEXT_VARIANTS)
    _accept(container, table, FindingCode.TEXT_WHITESPACE)
    summary = container.cleaning.build_silver("acme", "ana", table)
    codes = [s.code for s in summary.steps]
    assert codes[:3] == [
        FindingCode.TEXT_WHITESPACE,
        FindingCode.TEXT_VARIANTS,
        FindingCode.DUPLICATE_ROWS,
    ]
    assert set(codes[3:]) == {FindingCode.DATE_MIXED_FORMATS, FindingCode.TYPE_CONVERSION}
    rows = _silver(container)
    assert len(rows) == 24
    assert {row[2] for row in rows} == {"David", "Colón"}
    assert rows[1][3] is None
    assert summary.deleted_rows == 1
    assert summary.emptied_cells == 1
    assert summary.score_after.total > summary.score_before.total


def test_ignored_findings_change_nothing(container: Container) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.DUPLICATE_ROWS)
    request = DecisionRequest(action=Action.IGNORE)
    container.cleaning.decide("acme", "ana", table, finding.id, request)
    assert container.cleaning.build_silver("acme", "ana", table).steps == []


def test_a_decision_can_be_undone(container: Container) -> None:
    table = _upload(container)
    _accept(container, table, FindingCode.DUPLICATE_ROWS)
    container.cleaning.build_silver("acme", "ana", table)
    assert len(_silver(container)) == 24
    finding = _finding(container, table, FindingCode.DUPLICATE_ROWS)
    container.cleaning.undo("acme", "ana", table, finding.id)
    container.cleaning.build_silver("acme", "ana", table)
    assert len(_silver(container)) == 25


# ---------------------------------------------------------------- questions and edits


def test_accepting_a_question_without_choosing_is_rejected(container: Container) -> None:
    csv = "Cantidad,Precio,Total\n1,2,2\n2,2,4\n3,2,9\n4,2,8\n"
    table = _upload(container, csv)
    with pytest.raises(InvalidDecisionError):
        _accept(container, table, FindingCode.COHERENCE_TOTAL)


def test_choosing_an_option(container: Container) -> None:
    csv = "Cantidad,Precio,Total\n1,2,2\n2,2,4\n3,2,9\n4,2,8\n"
    table = _upload(container, csv)
    finding = _finding(container, table, FindingCode.COHERENCE_TOTAL)
    container.cleaning.decide(
        "acme",
        "ana",
        table,
        finding.id,
        DecisionRequest(action=Action.EDIT, option_id=FixId.RECOMPUTE_TOTAL),
    )
    container.cleaning.build_silver("acme", "ana", table)
    assert _silver(container)[2] == ("3", "2", "6.0")


def test_edited_sql_is_used(container: Container) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.TEXT_WHITESPACE)
    sql = "UPDATE target SET ciudad = 'DAVID' WHERE ciudad LIKE 'David%'"
    container.cleaning.decide(
        "acme", "ana", table, finding.id, DecisionRequest(action=Action.EDIT, sql=sql)
    )
    container.cleaning.build_silver("acme", "ana", table)
    assert _silver(container)[0][2] == "DAVID"


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE target",
        "UPDATE bronze.ventas SET ciudad = 'x'",
        "UPDATE target SET ciudad = (SELECT content FROM read_text('x'))",
        "UPDATE target SET ciudad = 'x'; DELETE FROM target",
    ],
)
def test_edited_sql_goes_through_the_guard(container: Container, sql: str) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.TEXT_WHITESPACE)
    with pytest.raises(GuardError):
        container.cleaning.decide(
            "acme", "ana", table, finding.id, DecisionRequest(action=Action.EDIT, sql=sql)
        )
    with pytest.raises(GuardError):
        container.cleaning.preview(
            "acme", table, finding.id, DecisionRequest(action=Action.EDIT, sql=sql)
        )


def test_a_failing_edit_keeps_the_previous_silver_table(container: Container) -> None:
    table = _upload(container)
    container.cleaning.build_silver("acme", "ana", table)
    before = _silver(container)
    finding = _finding(container, table, FindingCode.TEXT_WHITESPACE)
    sql = "UPDATE target SET no_existe = 1"
    container.cleaning.decide(
        "acme", "ana", table, finding.id, DecisionRequest(action=Action.EDIT, sql=sql)
    )
    with pytest.raises(GuardError) as error:
        container.cleaning.build_silver("acme", "ana", table)
    assert error.value.code is GuardErrorCode.EXECUTION_ERROR
    assert _silver(container) == before
    with container.workspace("acme").connect() as con:
        names = con.execute("SELECT table_name FROM duckdb_tables() ORDER BY 1").fetchall()
    assert names == [("ventas",), ("ventas",)]


# ---------------------------------------------------------------- preview


def test_preview_shows_the_impact_and_changes_nothing(container: Container) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.TYPE_CONVERSION, "precio")
    request = DecisionRequest(action=Action.ACCEPT)
    preview = container.cleaning.preview("acme", table, finding.id, request)
    assert preview.emptied_cells == 1
    assert preview.deleted_rows == 0
    assert any(c.before == "N/A" and c.after is None and c.row == 3 for c in preview.samples)
    with container.workspace("acme").connect() as con:
        assert con.execute(
            "SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'silver'"
        ).fetchone() == (0,)


def test_preview_counts_deleted_rows(container: Container) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.DUPLICATE_ROWS)
    preview = container.cleaning.preview(
        "acme", table, finding.id, DecisionRequest(action=Action.ACCEPT)
    )
    assert (preview.deleted_rows, preview.changed_rows) == (1, 0)


def test_preview_counts_on_the_recommended_fixes(container: Container) -> None:
    """Nothing is approved yet, and "B/. 10.70" is still a text: it is read before."""
    csv = "Fecha,Factura,ITBMS,Total\n15/03/2026,F1,B/. 0.70,B/. 10.70\n"
    (table,) = container.uploads.load("acme", "ana", "ventas.csv", csv.encode()).tables
    finding = _finding(container, table.id, FindingCode.TAX_IN_TOTAL)
    request = DecisionRequest(action=Action.EDIT, option_id=FixId.TAKE_OUT_TAX)
    preview = container.cleaning.preview("acme", table.id, finding.id, request)
    assert (preview.changed_rows, preview.emptied_cells) == (1, 0)
    assert [(c.before, c.after) for c in preview.samples] == [("10.7000", "10.0000")]


# ---------------------------------------------------------------- remembered rules


def test_nothing_is_remembered_unless_the_user_asks(container: Container) -> None:
    first = _upload(container)
    _accept(container, first, FindingCode.DUPLICATE_ROWS)
    second = _upload(container)
    cards = container.cleaning.diagnose("acme", second).cards
    assert all(card.decision is None for card in cards)


def test_a_remembered_decision_applies_to_a_similar_file(container: Container) -> None:
    first = _upload(container)
    _accept(container, first, FindingCode.DUPLICATE_ROWS, remember=True)
    second = _upload(container)
    decided = [
        c for c in container.cleaning.diagnose("acme", second).cards if c.decision is not None
    ]
    assert [c.finding.code for c in decided] == [FindingCode.DUPLICATE_ROWS]
    assert decided[0].decision is not None
    assert decided[0].decision.from_rule
    summary = container.cleaning.build_silver("acme", "ana", second)
    assert summary.deleted_rows == 1


def test_a_rule_does_not_apply_to_a_different_file(container: Container) -> None:
    first = _upload(container)
    _accept(container, first, FindingCode.TYPE_CONVERSION, "precio", remember=True)
    second = _upload(container, "Precio,Nombre,Otro\n1.5,a,b\n2.5,c,d\n")
    cards = container.cleaning.diagnose("acme", second).cards
    assert all(card.decision is None for card in cards)


def test_a_rule_asks_again_if_it_would_lose_new_values(container: Container) -> None:
    first = _upload(container)
    _accept(container, first, FindingCode.TYPE_CONVERSION, "precio", remember=True)
    second = _upload(container, CSV.replace("N/A", "gratis"))
    card = next(
        c
        for c in container.cleaning.diagnose("acme", second).cards
        if c.finding.code is FindingCode.TYPE_CONVERSION and c.finding.columns == ["precio"]
    )
    assert card.decision is None


def test_a_rule_can_be_deleted(container: Container) -> None:
    first = _upload(container)
    _accept(container, first, FindingCode.DUPLICATE_ROWS, remember=True)
    (rule,) = container.cleaning.list_rules("acme")
    container.cleaning.delete_rule("acme", "ana", rule.id)
    assert container.cleaning.list_rules("acme") == []
    second = _upload(container)
    assert all(c.decision is None for c in container.cleaning.diagnose("acme", second).cards)


def test_undoing_a_remembered_decision_forgets_its_rule(container: Container) -> None:
    """The rule would give the same answer again, and undoing would change nothing."""
    first = _upload(container)
    _accept(container, first, FindingCode.DUPLICATE_ROWS, remember=True)
    finding = _finding(container, first, FindingCode.DUPLICATE_ROWS)
    container.cleaning.undo("acme", "ana", first, finding.id)
    assert container.cleaning.list_rules("acme") == []
    assert all(c.decision is None for c in container.cleaning.diagnose("acme", first).cards)
    assert [e.action for e in container.audit.list("acme")][-2:] == [
        "decision_undone",
        "rule_deleted",
    ]


def test_undoing_an_exception_goes_back_to_the_rule(container: Container) -> None:
    first = _upload(container)
    _accept(container, first, FindingCode.DUPLICATE_ROWS, remember=True)
    second = _upload(container)
    finding = _finding(container, second, FindingCode.DUPLICATE_ROWS)
    ignore = DecisionRequest(action=Action.IGNORE)
    container.cleaning.decide("acme", "ana", second, finding.id, ignore)
    container.cleaning.undo("acme", "ana", second, finding.id)
    assert len(container.cleaning.list_rules("acme")) == 1
    (decided,) = [c for c in container.cleaning.diagnose("acme", second).cards if c.decision]
    assert decided.decision is not None
    assert decided.decision.from_rule


def test_edited_sql_is_never_remembered(container: Container) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.TEXT_WHITESPACE)
    sql = "UPDATE target SET ciudad = 'x'"
    with pytest.raises(InvalidDecisionError):
        container.cleaning.decide(
            "acme",
            "ana",
            table,
            finding.id,
            DecisionRequest(action=Action.EDIT, sql=sql, remember=True),
        )


def test_rules_belong_to_one_company(container: Container) -> None:
    first = _upload(container)
    _accept(container, first, FindingCode.DUPLICATE_ROWS, remember=True)
    (rule,) = container.cleaning.list_rules("acme")
    other = _upload(container, company="otra")
    assert container.cleaning.list_rules("otra") == []
    assert all(c.decision is None for c in container.cleaning.diagnose("otra", other).cards)
    with pytest.raises(LookupError):
        container.cleaning.delete_rule("otra", "eva", rule.id)


def test_another_company_can_not_diagnose_or_clean_the_table(container: Container) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.DUPLICATE_ROWS)
    request = DecisionRequest(action=Action.ACCEPT)
    for call in (
        lambda: container.cleaning.diagnose("otra", table),
        lambda: container.cleaning.build_silver("otra", "eva", table),
        lambda: container.cleaning.preview("otra", table, finding.id, request),
        lambda: container.cleaning.decide("otra", "eva", table, finding.id, request),
        lambda: container.cleaning.undo("otra", "eva", table, finding.id),
    ):
        with pytest.raises(LookupError):
            call()


# ---------------------------------------------------------------- audit log


def test_everything_is_in_the_audit_log(container: Container) -> None:
    table = _upload(container)
    _accept(container, table, FindingCode.DUPLICATE_ROWS, remember=True)
    container.cleaning.build_silver("acme", "ana", table)
    actions = [entry.action for entry in container.audit.list("acme")]
    assert actions == [
        "file_loaded",
        "finding_decided",
        "rule_saved",
        "silver_started",
        "silver_step",
        "silver_built",
    ]


def test_a_failed_step_is_in_the_audit_log(container: Container) -> None:
    table = _upload(container)
    finding = _finding(container, table, FindingCode.TEXT_WHITESPACE)
    container.cleaning.decide(
        "acme",
        "ana",
        table,
        finding.id,
        DecisionRequest(action=Action.EDIT, sql="UPDATE target SET no_existe = 1"),
    )
    with pytest.raises(GuardError):
        container.cleaning.build_silver("acme", "ana", table)
    assert container.audit.list("acme")[-1].action == "silver_failed"


def test_exported_script_rebuilds_the_silver_table(container: Container) -> None:
    table = _upload(container)
    for code in (FindingCode.TEXT_WHITESPACE, FindingCode.DUPLICATE_ROWS):
        _accept(container, table, code)
    _accept(container, table, FindingCode.TYPE_CONVERSION, "precio")
    container.cleaning.build_silver("acme", "ana", table)
    script = export_sql(container.audit.list("acme"))

    con = duckdb.connect()
    con.execute("CREATE SCHEMA bronze; CREATE SCHEMA silver")
    con.execute(
        "CREATE TABLE bronze.ventas "
        "(_dg_row BIGINT, factura VARCHAR, fecha VARCHAR, ciudad VARCHAR, precio VARCHAR)"
    )
    con.executemany("INSERT INTO bronze.ventas VALUES (?, ?, ?, ?, ?)", _bronze(container))
    con.execute(script)
    rebuilt = con.execute(
        "SELECT * EXCLUDE (_dg_row) FROM silver.ventas ORDER BY _dg_row"
    ).fetchall()
    assert rebuilt == _silver(container)


def test_file_names_can_not_inject_sql_in_the_exported_script(container: Container) -> None:
    container.uploads.load("acme", "ana", "x\nDROP TABLE y; --.csv", b"a,b\nx,1\n")
    script = export_sql(container.audit.list("acme"))
    assert all(line.startswith("--") or not line for line in script.splitlines())


def test_the_same_number_written_differently_is_not_a_change(container: Container) -> None:
    table = _upload(container, "Precio\n3.00\n1.50\n12.50 $\n7\n8\n9\n10\n11\n12\n13\n")
    finding = _finding(container, table, FindingCode.TYPE_CONVERSION)
    preview = container.cleaning.preview(
        "acme", table, finding.id, DecisionRequest(action=Action.ACCEPT)
    )
    assert [s.before for s in preview.samples] == ["12.50 $"]
    assert preview.changed_rows == 1


def test_losing_leading_zeros_is_a_change(container: Container) -> None:
    table = _upload(container, "Dato,N\n0012,a \n0013,b\n")
    finding = _finding(container, table, FindingCode.TEXT_WHITESPACE)
    sql = "ALTER TABLE target ALTER COLUMN dato TYPE BIGINT USING CAST(dato AS BIGINT)"
    preview = container.cleaning.preview(
        "acme", table, finding.id, DecisionRequest(action=Action.EDIT, sql=sql)
    )
    assert preview.changed_rows == 2


def test_a_row_changed_by_two_fixes_counts_once(container: Container) -> None:
    table = _upload(container)
    _accept(container, table, FindingCode.TEXT_WHITESPACE)
    _accept(container, table, FindingCode.DATE_MIXED_FORMATS)
    summary = container.cleaning.build_silver("acme", "ana", table)
    assert sum(step.changed_rows for step in summary.steps) > summary.rows_before - 1
    assert summary.changed_rows == 24  # every row but the one already in ISO format
