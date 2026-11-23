"""Read CSV, Excel and JSON files without changing their content."""

from dataguia.ingestion.errors import IngestionError, IngestionErrorCode
from dataguia.ingestion.models import ColumnName, IngestionLimits, RawTable
from dataguia.ingestion.reader import read_file

__all__ = [
    "ColumnName",
    "IngestionError",
    "IngestionErrorCode",
    "IngestionLimits",
    "RawTable",
    "read_file",
]
