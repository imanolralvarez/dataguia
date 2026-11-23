"""Safe technical names: ``snake_case``, ASCII only, never repeated."""

import re
import unicodedata
from collections.abc import Collection, Sequence

from dataguia.ingestion.models import ColumnName

MAX_NAME_LENGTH = 60


def to_technical_name(original: str) -> str:
    """Turn any text into a safe identifier. May return an empty string."""
    ascii_text = unicodedata.normalize("NFKD", original).encode("ascii", "ignore").decode()
    name = re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip("_")
    if name[:1].isdigit():
        name = f"c_{name}"
    return name[:MAX_NAME_LENGTH].strip("_")


def unique_name(name: str, taken: Collection[str]) -> str:
    """Add a numeric suffix if the name is already used."""
    candidate, suffix = name, 2
    while candidate in taken:
        candidate = f"{name}_{suffix}"
        suffix += 1
    return candidate


def resolve_column_names(originals: Sequence[str | None]) -> list[ColumnName]:
    """Give every column a unique technical name, keeping the original one."""
    taken: set[str] = set()
    columns: list[ColumnName] = []
    for position, raw in enumerate(originals, start=1):
        original = (raw or "").strip() or None
        base = to_technical_name(original) if original else ""
        technical = unique_name(base or f"column_{position}", taken)
        taken.add(technical)
        columns.append(ColumnName(original=original, technical=technical))
    return columns
