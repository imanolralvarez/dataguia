"""Find the header row when the file starts with titles or blank lines."""

import re
from collections.abc import Sequence

from dataguia.ingestion.models import Row

# A header must fill most of the table's width, and most of its cells must be names.
MIN_WIDTH_RATIO = 0.6
MIN_NAME_RATIO = 0.5
ROWS_TO_SCAN = 30

_YEAR = re.compile(r"(19|20)\d{2}")
_VALUE = re.compile(
    r"""(B/\.|[$€+-]|\s)*[\d.,\s]+[%$€]?        # numbers and money
      | \d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(\s.*)?  # dates
      | true | false""",
    re.VERBOSE | re.IGNORECASE,
)


def _looks_like_name(cell: str) -> bool:
    text = cell.strip()
    return bool(_YEAR.fullmatch(text)) or not _VALUE.fullmatch(text)


def detect_header_row(grid: Sequence[Row]) -> int | None:
    """Return the 0-based index of the header, or ``None`` if there isn't one."""
    sample = [[cell for cell in row if cell and cell.strip()] for row in grid[:ROWS_TO_SCAN]]
    width = max((len(cells) for cells in sample), default=0)
    for index, cells in enumerate(sample):
        if not cells or len(cells) < width * MIN_WIDTH_RATIO:
            continue
        names = sum(_looks_like_name(cell) for cell in cells)
        return index if names >= len(cells) * MIN_NAME_RATIO else None
    return None
