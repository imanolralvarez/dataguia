"""Real file type, encoding and separator detection."""

import io
import zipfile
from pathlib import Path

import pytest

from dataguia.ingestion.csv_reader import decode, detect_delimiter
from dataguia.ingestion.detect import FileKind, detect_kind
from dataguia.ingestion.errors import IngestionError, IngestionErrorCode


def _zip(*names: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in names:
            archive.writestr(name, "x")
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("ventas_sucias.csv", FileKind.CSV),
        ("varias_hojas.xlsx", FileKind.XLSX),
        ("clientes.json", FileKind.JSON),
    ],
)
def test_real_files_are_recognized(fixtures_dir: Path, name: str, kind: FileKind) -> None:
    assert detect_kind(name, (fixtures_dir / name).read_bytes()) is kind


def test_extension_is_case_insensitive() -> None:
    assert detect_kind("VENTAS.CSV", b"a,b\n1,2\n") is FileKind.CSV


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("virus.exe", b"MZ\x90", IngestionErrorCode.UNSUPPORTED_EXTENSION),
        ("sin_extension", b"a,b", IngestionErrorCode.UNSUPPORTED_EXTENSION),
        ("viejo.xls", b"\xd0\xcf\x11\xe0", IngestionErrorCode.LEGACY_EXCEL),
        ("vacio.csv", b"", IngestionErrorCode.EMPTY_FILE),
        ("blanco.csv", b"  \n \n", IngestionErrorCode.EMPTY_FILE),
        ("falso.csv", b"MZ\x90\x00\x03\x00", IngestionErrorCode.CONTENT_MISMATCH),
        ("falso.csv", b"%PDF-1.7 text", IngestionErrorCode.CONTENT_MISMATCH),
        ("falso.csv", _zip("a.txt"), IngestionErrorCode.CONTENT_MISMATCH),
        ("falso.xlsx", b"a,b\n1,2", IngestionErrorCode.CONTENT_MISMATCH),
        ("falso.xlsx", _zip("a.txt"), IngestionErrorCode.CONTENT_MISMATCH),
        (
            "macro.xlsx",
            _zip("[Content_Types].xml", "xl/workbook.xml", "xl/vbaProject.bin"),
            IngestionErrorCode.MACROS_NOT_ALLOWED,
        ),
        ("roto.json", b"{not json", IngestionErrorCode.CONTENT_MISMATCH),
    ],
)
def test_bad_files_are_rejected(name: str, content: bytes, code: IngestionErrorCode) -> None:
    with pytest.raises(IngestionError) as error:
        detect_kind(name, content)
    assert error.value.code is code


@pytest.mark.parametrize(
    ("raw", "encoding", "text"),
    [
        ("año".encode(), "utf-8", "año"),
        ("año".encode("utf-8-sig"), "utf-8-sig", "año"),
        ("año".encode("latin-1"), "cp1252", "año"),
        ("año €".encode("cp1252"), "cp1252", "año €"),
        ("año".encode("utf-16"), "utf-16", "año"),
        (b"a\x81o", "latin-1", "a\x81o"),
    ],
)
def test_encoding(raw: bytes, encoding: str, text: str) -> None:
    decoded = decode(raw)
    assert (decoded.encoding, decoded.text) == (encoding, text)


@pytest.mark.parametrize(
    ("text", "delimiter"),
    [
        ("a,b,c\n1,2,3\n", ","),
        ("a;b;c\n1,5;2,5;3,5\n", ";"),
        ("a\tb\n1\t2\n", "\t"),
        ("a|b\n1|2\n", "|"),
        ('a,b\n"x;y;z",2\n"p;q;r",3\n', ","),
        ("solo\nuna\ncolumna\n", ","),
    ],
)
def test_delimiter(text: str, delimiter: str) -> None:
    assert detect_delimiter(text) == delimiter
