"""Read every sheet of an Excel file as text."""

import datetime as dt
import io
import zipfile

from openpyxl import load_workbook

from dataguia.ingestion.errors import IngestionError, IngestionErrorCode
from dataguia.ingestion.models import IngestionLimits, NumberedRow

BYTES_PER_MB = 1024 * 1024


def _check_uncompressed_size(content: bytes, limits: IngestionLimits) -> None:
    """Reject "zip bombs": small files that expand to gigabytes."""
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        total = sum(entry.file_size for entry in archive.infolist())
    if total > limits.max_uncompressed_mb * BYTES_PER_MB:
        raise IngestionError(
            IngestionErrorCode.TOO_LARGE_UNCOMPRESSED, limit_mb=limits.max_uncompressed_mb
        )


def cell_to_text(value: object) -> str | None:
    """Write a cell value as text without losing information."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, dt.datetime):
        if value.time() == dt.time():
            return value.date().isoformat()
        return value.isoformat(sep=" ")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def read_excel_sheets(
    content: bytes, limits: IngestionLimits
) -> list[tuple[str, list[NumberedRow]]]:
    """Return ``(sheet name, non-empty rows)`` for each sheet."""
    _check_uncompressed_size(content, limits)
    sheets: list[tuple[str, list[NumberedRow]]] = []
    try:
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        for sheet in book.worksheets:
            # Some programs store a wrong sheet size; ignore it and read what is there.
            sheet.reset_dimensions()
            rows: list[NumberedRow] = []
            for number, values in enumerate(sheet.iter_rows(values_only=True), start=1):
                cells = [cell_to_text(value) for value in values]
                if any(cell and cell.strip() for cell in cells):
                    rows.append(NumberedRow(number, cells))
                if len(rows) > limits.max_rows + 1:
                    raise IngestionError(IngestionErrorCode.TOO_MANY_ROWS, limit=limits.max_rows)
            sheets.append((sheet.title, rows))
        book.close()
    except IngestionError:
        raise
    # openpyxl raises many different errors on damaged files; all mean "can't read it".
    except Exception as exc:
        raise IngestionError(IngestionErrorCode.UNREADABLE) from exc
    return sheets
