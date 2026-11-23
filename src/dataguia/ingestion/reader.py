"""Entry point: turn the bytes of a file into raw text tables."""

from dataguia.ingestion.csv_reader import read_csv_rows
from dataguia.ingestion.detect import FileKind, detect_kind
from dataguia.ingestion.errors import IngestionError, IngestionErrorCode
from dataguia.ingestion.excel_reader import read_excel_sheets
from dataguia.ingestion.header import ROWS_TO_SCAN, detect_header_row
from dataguia.ingestion.json_reader import read_json_tables
from dataguia.ingestion.models import IngestionLimits, NumberedRow, RawTable, Row
from dataguia.ingestion.names import resolve_column_names


def _used_width(rows: list[NumberedRow]) -> int:
    """Number of columns, ignoring empty ones at the right."""
    return max(
        (i for row in rows for i, cell in enumerate(row.cells, start=1) if cell is not None),
        default=0,
    )


def _build_table(
    sheet: str | None, rows: list[NumberedRow], limits: IngestionLimits, *, is_json: bool
) -> RawTable | None:
    """Split header and data. Returns ``None`` when there are no data rows."""
    header = 0 if is_json else detect_header_row([row.cells for row in rows[:ROWS_TO_SCAN]])
    data = rows if header is None else rows[header + 1 :]
    if not data:
        return None
    if len(data) > limits.max_rows:
        raise IngestionError(IngestionErrorCode.TOO_MANY_ROWS, limit=limits.max_rows)
    width = _used_width(data if header is None else [rows[header], *data])
    if width > limits.max_columns:
        raise IngestionError(IngestionErrorCode.TOO_MANY_COLUMNS, limit=limits.max_columns)

    def fit(cells: Row) -> Row:
        return (cells + [None] * width)[:width]

    names = fit([] if header is None else rows[header].cells)
    return RawTable(
        sheet=sheet,
        header_row=None if header is None or is_json else rows[header].number,
        columns=resolve_column_names(names),
        rows=[fit(row.cells) for row in data],
        row_numbers=[row.number for row in data],
    )


def read_file(filename: str, content: bytes, limits: IngestionLimits) -> list[RawTable]:
    """Read a CSV, Excel or JSON file. Raises ``IngestionError`` if it can't."""
    kind = detect_kind(filename, content)
    sources: list[tuple[str | None, list[NumberedRow]]] = []
    match kind:
        case FileKind.CSV:
            sources.append((None, read_csv_rows(content)))
        case FileKind.XLSX:
            sources.extend(read_excel_sheets(content, limits))
        case FileKind.JSON:
            sources.extend(read_json_tables(content))
    tables = [
        table
        for sheet, rows in sources
        if (table := _build_table(sheet, rows, limits, is_json=kind is FileKind.JSON))
    ]
    if not tables:
        raise IngestionError(IngestionErrorCode.NO_TABLES)
    return tables
