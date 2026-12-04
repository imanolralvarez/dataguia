"""The demo file, from bytes to diagnosis."""

from pathlib import Path

from dataguia.ingestion import IngestionLimits, read_file
from dataguia.profiling.table_kind import TableKind
from dataguia.validation import FindingCode, ValidationConfig, validate_table
from tests.validation.helpers import TODAY


def test_dirty_sales_file(fixtures_dir: Path) -> None:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    (table,) = read_file("ventas_sucias.csv", content, IngestionLimits())
    data = {c.technical: [r[i] for r in table.rows] for i, c in enumerate(table.columns)}
    report = validate_table(table.columns, data, table.row_numbers, ValidationConfig(), TODAY)
    assert report.kind.kind is TableKind.SALES
    assert {f.code for f in report.findings} == {
        FindingCode.DUPLICATE_ROWS,
        FindingCode.DATE_IMPOSSIBLE,
        FindingCode.COHERENCE_TOTAL,
        FindingCode.TYPE_CONVERSION,
        FindingCode.DATE_MIXED_FORMATS,
        FindingCode.TEXT_VARIANTS,
        FindingCode.CATALOG_UNKNOWN,
        # The sale with quantity and total below zero is a return, not a mistake.
        FindingCode.RETURNS_FOUND,
        FindingCode.DATE_FUTURE,
        FindingCode.TEXT_SIMILAR,
        FindingCode.DATE_EXCEL_SERIAL,
        FindingCode.NUMBER_OUTLIER,
        FindingCode.TEXT_WHITESPACE,
    }
    assert report.score.total < 100
