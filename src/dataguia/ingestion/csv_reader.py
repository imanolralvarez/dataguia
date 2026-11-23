"""Read CSV files with unknown encoding and separator."""

import csv
import io
from collections import Counter
from dataclasses import dataclass

from dataguia.ingestion.errors import IngestionError, IngestionErrorCode
from dataguia.ingestion.models import NumberedRow

DELIMITERS = (",", ";", "\t", "|")
SAMPLE_LINES = 50


@dataclass(frozen=True)
class DecodedText:
    """Text plus the encoding that was used to read it."""

    text: str
    encoding: str


def decode(content: bytes) -> DecodedText:
    """Decode bytes trying the encodings used by Excel and most systems.

    UTF-8 is strict, so if it fits it is almost certainly right. ``latin-1`` accepts
    anything, so it goes last.
    """
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        candidates = ["utf-16"]
    elif content.startswith(b"\xef\xbb\xbf"):
        candidates = ["utf-8-sig"]
    else:
        candidates = ["utf-8", "cp1252", "latin-1"]
    for encoding in candidates:
        try:
            return DecodedText(content.decode(encoding), encoding)
        except UnicodeDecodeError:
            continue
    raise IngestionError(IngestionErrorCode.UNREADABLE)


def detect_delimiter(text: str) -> str:
    """Pick the separator that splits most lines into the same number of columns."""
    lines = [line for line in text.splitlines()[:SAMPLE_LINES] if line.strip()]
    best, best_score = DELIMITERS[0], (0, 0)
    for delimiter in DELIMITERS:
        widths = Counter(len(row) for row in csv.reader(lines, delimiter=delimiter))
        widths.pop(1, None)
        if not widths:
            continue
        columns, matching_lines = max(widths.items(), key=lambda item: (item[1], item[0]))
        if (matching_lines, columns) > best_score:
            best, best_score = delimiter, (matching_lines, columns)
    return best


def read_csv_rows(content: bytes) -> list[NumberedRow]:
    """Return every non-empty row as text. Empty cells become ``None``."""
    text = decode(content).text
    rows: list[NumberedRow] = []
    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=detect_delimiter(text))
        for number, cells in enumerate(reader, start=1):
            if any(cell.strip() for cell in cells):
                rows.append(NumberedRow(number, [cell or None for cell in cells]))
    except csv.Error as exc:
        raise IngestionError(IngestionErrorCode.UNREADABLE) from exc
    return rows
