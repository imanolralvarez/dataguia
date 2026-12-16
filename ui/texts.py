"""Translated texts for the UI, safe to render."""

import json
import re
from collections import Counter
from collections.abc import Iterable

import streamlit as st

from dataguia.api.client import ApiError
from dataguia.i18n import MissingTranslationError, get_translator
from dataguia.settings import get_settings
from dataguia.storage.uploads import TableInfo
from dataguia.validation import Finding, FixOption

_MARKDOWN = re.compile(r"([\\`*_{}\[\]()<>#+\-.!|~$:&])")

SESSION_KEY = "_session"
"""The login's token. Only a server with a password has one."""
_LABELS = "_table_labels"
_COLUMNS = "_column_labels"
# Excel's own names say nothing about the table, so those keep the file's name.
_GENERIC_SHEET = re.compile(r"^(hoja|sheet|tabla|table|libro|book)\s*\d*$", re.IGNORECASE)


def t(key: str, **params: object) -> str:
    """Translate into the language the user picked."""
    return get_translator().t(key, st.session_state.locale, **params)


def private_text(key: str) -> str:
    """A text about where the data is kept: the demo, a server with a login or this computer."""
    if get_settings().demo.enabled:
        return t(f"{key}_demo")
    return t(f"{key}_server" if SESSION_KEY in st.session_state else key)


def translate_uploader(limit_mb: int, where: str = ":root") -> None:
    """Streamlit writes its upload box in English only: style.css shows these words instead.

    ``where`` is the CSS selector of one box whose limit is not the usual one.
    """
    limit = t("upload.limit", size=limit_mb)
    words = {"--upload-button": t("upload.button"), "--upload-limit": limit}
    rules = "".join(f"{name}: {json.dumps(text)};" for name, text in words.items())
    st.html(f"<style>{where} {{{rules}}}</style>")


def provider_name(code: str | None) -> str:
    """Name of an AI provider. One without a text is shown as it is, escaped."""
    key = f"ai_providers.{code}"
    if _has_text(key):
        return t(key)
    return plain(code or "")


# Already shown in the SQL column.
_AUDIT_HIDDEN = frozenset({"proposed_sql", "sql"})
_AUDIT_MAX_CHARS = 300


def _has_text(key: str) -> bool:
    return key in get_translator().catalogs[st.session_state.locale]


def _audit_value(value: object) -> str:
    if isinstance(value, bool):
        return t("audit_keys.yes") if value else t("audit_keys.no")
    if isinstance(value, dict):
        return ", ".join(f"{name} {_audit_value(item)}" for name, item in value.items())
    if isinstance(value, list | tuple):
        return ", ".join(_audit_value(item) for item in value)
    return str(value)


# Codes in the log that have a name for people.
_AUDIT_CODES = {"finding": "rule_names", "option": "fixes", "decision": "audit_decisions"}
_AUDIT_TABLES = frozenset({"table", "left_table", "right_table"})


def _audit_text(key: str, value: object) -> str:
    if key in _AUDIT_TABLES and isinstance(value, str):
        return str(st.session_state.get(_LABELS, {}).get(value, value))
    if key in _AUDIT_CODES and isinstance(value, str) and _has_text(f"{_AUDIT_CODES[key]}.{value}"):
        try:
            return t(f"{_AUDIT_CODES[key]}.{value}")
        except MissingTranslationError:
            # Some names need details the log doesn't keep, such as the type to convert to.
            return value.replace("_", " ")
    return _audit_value(value)


def audit_detail(detail: dict[str, object]) -> str:
    """One log entry in words, for a table cell (not markdown, so nothing to escape)."""
    parts = []
    for key, value in detail.items():
        if key in _AUDIT_HIDDEN or value in (None, "", [], {}):
            continue
        label_key = f"audit_keys.{key}"
        label = t(label_key) if _has_text(label_key) else key.replace("_", " ")
        parts.append(f"{label}: {_audit_text(key, value)}")
    text = " · ".join(parts)
    return text if len(text) <= _AUDIT_MAX_CHARS else text[: _AUDIT_MAX_CHARS - 1] + "…"


def table_labels(tables: Iterable[tuple[str, str | None]]) -> dict[str, str]:
    """For each table (name, sheet), the sheet's name when it says what the table is."""
    tables = list(tables)
    repeated = Counter(sheet.strip().casefold() for _, sheet in tables if sheet)
    return {
        name: sheet.strip()
        for name, sheet in tables
        if sheet
        and not _GENERIC_SHEET.match(sheet.strip())
        and repeated[sheet.strip().casefold()] == 1
    }


def remember_tables(tables: Iterable[TableInfo]) -> None:
    """Keep the names to show for this company's tables and columns."""
    tables = list(tables)
    st.session_state[_LABELS] = table_labels((table.name, table.sheet) for table in tables)
    st.session_state[_COLUMNS] = {
        (table.name, column.technical): column.original
        for table in tables
        for column in table.columns
        if column.original
    }


def column_name(table: str, column: str) -> str:
    """A column as it is written in the owner's file, safe to render."""
    return plain(st.session_state.get(_COLUMNS, {}).get((table, column), column))


def table_name(name: str) -> str:
    """A table as its owner calls it, safe to render."""
    return plain(st.session_state.get(_LABELS, {}).get(name, name))


def month_name(label: str) -> str:
    """'2026-02' as the person reads it: 'feb 2026'. Anything else stays as it is."""
    year, _, month = label.partition("-")
    key = f"months.{month}"
    if not (year.isdigit() and _has_text(key)):
        return label
    return f"{t(key)} {year}"


def plain(text: object) -> str:
    """Escape markdown. Text from files is data: it must never become links or images."""
    return _MARKDOWN.sub(r"\\\1", " ".join(str(text).split()))


def _translate_params(params: dict[str, str | int | float]) -> dict[str, str]:
    """Translate codes such as a type, and escape everything that comes from the file."""
    translated: dict[str, str] = {}
    for name, value in params.items():
        if name in ("type", "majority"):
            translated[name] = t(f"types.{value}")
        elif name == "catalog":
            translated[name] = t(f"catalogs.{value}")
        else:
            translated[name] = plain(value)
    return translated


def finding_text(finding: Finding, part: str) -> str:
    """Title, message or reason of a finding."""
    params = _translate_params(finding.params)
    return t(f"findings.{finding.code}.{part}", affected=finding.affected_rows, **params)


def asked_text(finding: Finding, part: str) -> str:
    """The question about a finding, why it matters, how to know, or what a button says."""
    params = _translate_params(finding.params)
    return t(f"asks.{finding.code}.{part}", affected=finding.affected_rows, **params)


def fix_label(option: FixOption) -> str:
    """Name of a correction."""
    return t(f"fixes.{option.id}", **_translate_params(option.params))


def error_text(error: ApiError) -> str:
    """Message of an API error."""
    return t(f"errors.{error.code}", **error.params)
