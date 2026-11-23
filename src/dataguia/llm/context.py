"""Build what the model sees: the schema, the profile and at most 20 sample rows."""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from dataguia.llm.config import LLMConfig
from dataguia.llm.masking import MASK, is_sensitive_column, mask_text
from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.types import NUMERIC_TYPES, ValueType
from dataguia.validation import TableReport

# Only these ranges are sent. The range of a text column would be two more cells.
_TYPES_WITH_RANGE = NUMERIC_TYPES | {ValueType.DATE, ValueType.PERCENT}
MAX_NAME_CHARS = 80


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

    table: str
    kind: str | None
    rows: int
    columns: list[ColumnPayload]
    omitted_columns: int = 0
    masked_columns: list[str]
    sample_rows: list[list[str | None]]

    def to_prompt(self) -> str:
        """Write it as a block of data.

        ``<`` is escaped, so no cell can close the block and pretend to be an
        instruction. The JSON inside still means exactly the same.
        """
        json = self.model_dump_json().replace("<", "\\u003c").replace(">", "\\u003e")
        return f"<data>{json}</data>"


def _column(profile: ColumnProfile, *, masked: bool) -> ColumnPayload:
    has_range = profile.final_type in _TYPES_WITH_RANGE and not masked
    return ColumnPayload(
        name=profile.name,
        original_name=profile.original[:MAX_NAME_CHARS] if profile.original else None,
        type=profile.final_type,
        empty_ratio=profile.null_ratio,
        distinct_values=profile.distinct,
        minimum=profile.minimum if has_range else None,
        maximum=profile.maximum if has_range else None,
    )


def _cell(
    value: str | None, profile: ColumnProfile, limit: int, *, masked: bool, masking: bool
) -> str | None:
    if value is None:
        return None
    if masked:
        return MASK
    text = mask_text(value, profile) if masking else value
    return text if len(text) <= limit else f"{text[:limit]}…"


def _sample_positions(rows: int, wanted: int) -> list[int]:
    """Rows spread over the whole table; the first ones are often not typical."""
    if rows <= wanted:
        return list(range(rows))
    return [i * rows // wanted for i in range(wanted)]


def build_payload(
    name: str,
    report: TableReport,
    data: Mapping[str, Sequence[str | None]],
    config: LLMConfig,
    *,
    mask_sensitive: bool,
) -> TablePayload:
    """Build the payload within every limit: rows, cell length and total size."""
    profiles = report.columns
    masked = {p.name for p in profiles if mask_sensitive and is_sensitive_column(p, data[p.name])}
    payload = TablePayload(
        table=name,
        kind=report.kind.kind,
        rows=report.row_count,
        columns=[_column(p, masked=p.name in masked) for p in profiles],
        masked_columns=[p.name for p in profiles if p.name in masked],
        sample_rows=[
            [
                _cell(
                    data[p.name][i],
                    p,
                    config.max_cell_chars,
                    masked=p.name in masked,
                    masking=mask_sensitive,
                )
                for p in profiles
            ]
            for i in _sample_positions(report.row_count, config.max_sample_rows)
        ],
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
