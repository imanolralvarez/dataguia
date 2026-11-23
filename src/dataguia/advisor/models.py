"""Data structures of the advisor."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel, Field

from dataguia.profiling.column import ColumnProfile
from dataguia.profiling.table_kind import TableKind


class AdvisorConfig(BaseModel):
    """Thresholds of the advisor. Set with ``DATAGUIA_ADVISOR__<NAME>``."""

    min_match: float = Field(default=0.3, gt=0, le=1)
    """Columns with the same meaning need at least this share of common values."""
    min_match_by_content: float = Field(default=0.5, gt=0, le=1)
    """Columns without a common meaning need more evidence."""
    min_distinct_by_content: int = Field(default=5, ge=1)
    sure_match: float = Field(default=0.9, gt=0, le=1)
    """Below this share, the app asks instead of assuming."""
    max_examples: int = Field(default=5, ge=1)


@dataclass(frozen=True)
class AdvisorTable:
    """A table as the advisor sees it."""

    id: str
    name: str
    kind: TableKind | None
    profiles: Sequence[ColumnProfile]
    data: Mapping[str, Sequence[str | None]]


class Cardinality(StrEnum):
    """How many rows of one table match one row of the other."""

    ONE_TO_ONE = "one_to_one"
    MANY_TO_ONE = "many_to_one"
    MANY_TO_MANY = "many_to_many"


class Relation(BaseModel):
    """Two columns that connect two tables, checked with the real values."""

    left_table: str
    left_column: str
    right_table: str
    right_column: str
    match_ratio: float
    """Share of the different values on the left that exist on the right."""
    cardinality: Cardinality
    same_name: bool
    zeros_differ: bool
    """They only match after ignoring the zeros at the start."""
    needs_question: bool
    only_left: list[str]
    only_right: list[str]


class Recommendation(BaseModel):
    """Another kind of table worth uploading. Texts are ``advice.<from>_<kind>``."""

    from_kind: TableKind
    from_table: str
    kind: TableKind
    join_column: str | None
    """Name of the user's column that connects them, if it exists."""
    join_concept: str


class Advice(BaseModel):
    """Everything the advisor says about a company."""

    kinds: list[TableKind]
    relations: list[Relation]
    recommendations: list[Recommendation]
