"""Errors raised while reading a file. The UI translates ``errors.<code>``."""

from enum import StrEnum


class IngestionErrorCode(StrEnum):
    """Every reason why a file can be rejected."""

    UNSUPPORTED_EXTENSION = "unsupported_extension"
    LEGACY_EXCEL = "legacy_excel"
    EMPTY_FILE = "empty_file"
    CONTENT_MISMATCH = "content_mismatch"
    MACROS_NOT_ALLOWED = "macros_not_allowed"
    UNREADABLE = "unreadable"
    NO_TABLES = "no_tables"
    TOO_MANY_ROWS = "too_many_rows"
    TOO_MANY_COLUMNS = "too_many_columns"
    TOO_LARGE = "too_large"
    TOO_LARGE_UNCOMPRESSED = "too_large_uncompressed"
    COMPANY_QUOTA = "company_quota"
    DEMO_FULL = "demo_full"
    ONLY_PEOPLE = "only_people"


class IngestionError(Exception):
    """A file can't be loaded. Carries a code and parameters, never a visible text."""

    def __init__(self, code: IngestionErrorCode, **params: str | int) -> None:
        super().__init__(code.value)
        self.code = code
        self.params = params
