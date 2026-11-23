"""Data structures produced by the readers."""

from dataclasses import dataclass

from pydantic import BaseModel, Field

Row = list[str | None]


class IngestionLimits(BaseModel):
    """Limits that protect the server from huge or malicious files."""

    max_rows: int = Field(default=500_000, gt=0)
    max_columns: int = Field(default=300, gt=0)
    max_uncompressed_mb: int = Field(default=300, gt=0)


class ColumnName(BaseModel):
    """Technical (safe) name of a column plus the name the user typed."""

    original: str | None
    technical: str


@dataclass(frozen=True)
class NumberedRow:
    """A non-empty row with its 1-based position in the source file."""

    number: int
    cells: Row


@dataclass(frozen=True)
class RawTable:
    """A table exactly as it came in the file: every value is text or empty."""

    sheet: str | None
    header_row: int | None
    columns: list[ColumnName]
    rows: list[Row]
    row_numbers: list[int]
