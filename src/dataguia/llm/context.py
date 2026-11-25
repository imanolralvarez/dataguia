"""Build what the model sees: the schema, the profile and at most 20 sample rows."""

import re
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, Field

from dataguia.ingestion.names import unique_name
from dataguia.llm.config import LLMConfig
from dataguia.llm.masking import MASK, is_sensitive_column, mask_text
from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.types import NUMERIC_TYPES, ValueType
from dataguia.validation import TableReport

# Only these ranges are sent. The range of a text column would be two more cells.
_TYPES_WITH_RANGE = NUMERIC_TYPES | {ValueType.DATE, ValueType.PERCENT}

# A small model obeys the sentences it reads, even inside the data block. So it never
# reads sentences: only short values, which are enough to understand a table.
WITHHELD = "[text]"
MAX_VALUE_CHARS = 30
MAX_VALUE_WORDS = 3
MAX_NAME_CHARS = 40
MAX_NAME_WORDS = 4
_PLAIN = re.compile(r"[\w .,\-/%$€#&()'*+:@]*")


class ColumnPayload(BaseModel):
    """What the model knows about a column."""

    name: str
    original_name: str | None
    type: ValueType
    empty_ratio: float
    distinct_values: int
    minimum: str | None
    maximum: str | None


class TablePayload(BaseModel):
    """Everything the model sees about a table."""

    kind: str | None
    rows: int
    columns: list[ColumnPayload]
    omitted_columns: int = 0
    masked_columns: list[str]
    sample_rows: list[list[str | None]]
    aliases: dict[str, str] = Field(default={}, exclude=True)
    """Short name -> real name, for columns whose name is a sentence."""

    def real_name(self, name: str) -> str:
        """Name of the column in the user's table."""
        return self.aliases.get(name, name)

    def to_prompt(self) -> str:
        """Write it as a block of data.

        ``<`` is escaped, so no cell can close the block and pretend to be an
        instruction. The JSON inside still means exactly the same.
        """
        json = self.model_dump_json().replace("<", "\\u003c").replace(">", "\\u003e")
        return f"<data>{json}</data>"


def _is_short(text: str, max_chars: int, max_words: int) -> bool:
    words = re.split(r"[\s_]+", text.strip())
    return len(text) <= max_chars and len(words) <= max_words and bool(_PLAIN.fullmatch(text))


def safe_name(name: str, fallback: str) -> str:
    """The name of a column, unless it is long enough to be a sentence."""
    return name if _is_short(name, MAX_NAME_CHARS, MAX_NAME_WORDS) else fallback


def _column(profile: ColumnProfile, name: str, *, masked: bool) -> ColumnPayload:
    has_range = profile.final_type in _TYPES_WITH_RANGE and not masked
    original = profile.original
    if original is not None and not _is_short(original, MAX_NAME_CHARS, MAX_NAME_WORDS):
        original = None
    return ColumnPayload(
        name=name,
        original_name=original,
        type=profile.final_type,
        empty_ratio=profile.null_ratio,
        distinct_values=profile.distinct,
        minimum=profile.minimum if has_range else None,
        maximum=profile.maximum if has_range else None,
    )


def _short_names(profiles: Sequence[ColumnProfile]) -> dict[str, str]:
    """Real name -> name for the model. Sentences become ``column_N``."""
    taken = {p.name for p in profiles}
    names: dict[str, str] = {}
    for position, profile in enumerate(profiles, start=1):
        name = profile.name
        if not _is_short(name, MAX_NAME_CHARS, MAX_NAME_WORDS):
            name = unique_name(f"column_{position}", taken)
            taken.add(name)
        names[profile.name] = name
    return names


def _cell(value: str | None, profile: ColumnProfile, *, masked: bool, masking: bool) -> str | None:
    if value is None:
        return None
    if masked:
        return MASK
    text = mask_text(value, profile) if masking else value
    return text if _is_short(text, MAX_VALUE_CHARS, MAX_VALUE_WORDS) else WITHHELD


def _sample_positions(rows: int, wanted: int) -> list[int]:
    """Rows spread over the whole table; the first ones are often not typical."""
    if rows <= wanted:
        return list(range(rows))
    return [i * rows // wanted for i in range(wanted)]


def build_payload(
    report: TableReport,
    data: Mapping[str, Sequence[str | None]],
    config: LLMConfig,
    *,
    mask_sensitive: bool,
) -> TablePayload:
    """Build the payload within every limit: rows, short values and total size.

    The table's name comes from the file's name, so it isn't sent.
    """
    profiles = report.columns
    masked = {p.name for p in profiles if mask_sensitive and is_sensitive_column(p, data[p.name])}
    names = _short_names(profiles)
    payload = TablePayload(
        kind=report.kind.kind,
        rows=report.row_count,
        columns=[_column(p, names[p.name], masked=p.name in masked) for p in profiles],
        masked_columns=[names[p.name] for p in profiles if p.name in masked],
        sample_rows=[
            [
                _cell(data[p.name][i], p, masked=p.name in masked, masking=mask_sensitive)
                for p in profiles
            ]
            for i in _sample_positions(report.row_count, config.max_sample_rows)
        ],
        aliases={short: real for real, short in names.items() if short != real},
    )
    while len(payload.to_prompt()) > config.max_prompt_chars:
        if payload.sample_rows:
            payload.sample_rows.pop()
        elif len(payload.columns) > 1:
            payload.columns.pop()
            payload.omitted_columns += 1
        else:
            break
    return payload
