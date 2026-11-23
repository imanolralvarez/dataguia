"""Check what a file really is, looking at its content and not only its name."""

import io
import json
import zipfile
from enum import StrEnum
from pathlib import PurePath

from dataguia.ingestion.errors import IngestionError, IngestionErrorCode


class FileKind(StrEnum):
    """Supported file formats."""

    CSV = "csv"
    XLSX = "xlsx"
    JSON = "json"


_UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")
_BINARY_SIGNATURES = (
    b"%PDF",
    b"PK\x03\x04",
    b"\x7fELF",
    b"\x89PNG",
    b"GIF8",
    b"\xff\xd8\xff",
    b"\xd0\xcf\x11\xe0",
    b"\x1f\x8b",
)


def _check_text(content: bytes) -> None:
    has_utf16_bom = content.startswith(_UTF16_BOMS)
    if content.startswith(_BINARY_SIGNATURES) or (b"\x00" in content and not has_utf16_bom):
        raise IngestionError(IngestionErrorCode.CONTENT_MISMATCH)


def _check_xlsx(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise IngestionError(IngestionErrorCode.CONTENT_MISMATCH) from exc
    if not {"[Content_Types].xml", "xl/workbook.xml"} <= names:
        raise IngestionError(IngestionErrorCode.CONTENT_MISMATCH)
    if any(name.lower().endswith("vbaproject.bin") for name in names):
        raise IngestionError(IngestionErrorCode.MACROS_NOT_ALLOWED)


def _check_json(content: bytes) -> None:
    try:
        json.loads(content)
    except (ValueError, RecursionError) as exc:
        raise IngestionError(IngestionErrorCode.CONTENT_MISMATCH) from exc


def detect_kind(filename: str, content: bytes) -> FileKind:
    """Return the file kind, or raise if it isn't what its extension says."""
    extension = PurePath(filename).suffix.lower().removeprefix(".")
    if extension == "xls":
        raise IngestionError(IngestionErrorCode.LEGACY_EXCEL)
    try:
        kind = FileKind(extension)
    except ValueError as exc:
        raise IngestionError(IngestionErrorCode.UNSUPPORTED_EXTENSION) from exc
    if not content.strip():
        raise IngestionError(IngestionErrorCode.EMPTY_FILE)
    if kind is FileKind.XLSX:
        _check_xlsx(content)
    else:
        _check_text(content)
        if kind is FileKind.JSON:
            _check_json(content)
    return kind
