"""Translated texts for the UI, safe to render."""

import re

import streamlit as st

from dataguia.api.client import ApiError
from dataguia.i18n import get_translator
from dataguia.validation import Finding, FixOption

_MARKDOWN = re.compile(r"([\\`*_{}\[\]()<>#+\-.!|~$:&])")


def t(key: str, **params: object) -> str:
    """Translate into the language the user picked."""
    return get_translator().t(key, st.session_state.locale, **params)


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


def audit_detail(detail: dict[str, object]) -> str:
    """One log entry in words, for a table cell (not markdown, so nothing to escape)."""
    parts = []
    for key, value in detail.items():
        if key in _AUDIT_HIDDEN or value in (None, "", [], {}):
            continue
        label_key = f"audit_keys.{key}"
        label = t(label_key) if _has_text(label_key) else key.replace("_", " ")
        parts.append(f"{label}: {_audit_value(value)}")
    text = " · ".join(parts)
    return text if len(text) <= _AUDIT_MAX_CHARS else text[: _AUDIT_MAX_CHARS - 1] + "…"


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


def fix_label(option: FixOption) -> str:
    """Name of a correction."""
    return t(f"fixes.{option.id}", **_translate_params(option.params))


def error_text(error: ApiError) -> str:
    """Message of an API error."""
    return t(f"errors.{error.code}", **error.params)
