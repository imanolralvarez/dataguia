"""What the user decides about each finding."""

import datetime as dt
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from dataguia.ingestion.models import ColumnName
from dataguia.profiling.types import ValueType
from dataguia.validation import Finding, FindingCode, FixId, QualityScore


class InvalidDecisionError(ValueError):
    """The decision is incomplete or doesn't match the finding. Carries a code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Action(StrEnum):
    """The three buttons of each card."""

    ACCEPT = "accept"
    EDIT = "edit"
    IGNORE = "ignore"


class DecisionRequest(BaseModel):
    """What the user clicked. ``EDIT`` needs an option or its own SQL."""

    action: Action
    option_id: FixId | None = None
    sql: str | None = None
    remember: bool = False


class DecisionInfo(BaseModel):
    """A decision that is in force."""

    model_config = ConfigDict(from_attributes=True)

    action: Action
    option_id: FixId | None
    sql: str | None
    from_rule: bool = False


class RuleInfo(BaseModel):
    """A remembered decision, visible and removable by the user."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    code: FindingCode
    finding_columns: list[str]
    table_columns: list[str]
    action: Action
    option_id: FixId | None
    created_by: str
    created_at: dt.datetime


class Card(BaseModel):
    """A finding plus the decision about it, if there is one."""

    finding: Finding
    decision: DecisionInfo | None


class ColumnSummary(BaseModel):
    """Profile of a column, ready to show."""

    name: str
    original: str | None
    type: ValueType
    expected_type: ValueType | None
    confidence: float
    null_ratio: float
    distinct: int
    minimum: str | None
    maximum: str | None
    top_values: list[str]
    exceptions: list[str]


class Diagnosis(BaseModel):
    """Everything the user sees about a table."""

    table_id: str
    table_name: str
    row_count: int
    kind: str | None
    kind_evidence: list[str]
    score: QualityScore
    weights: dict[str, float]
    column_names: list[ColumnName]
    columns: list[ColumnSummary]
    cards: list[Card]


class CellChange(BaseModel):
    """A cell before and after a fix."""

    row: int
    column: str
    before: str | None
    after: str | None


class Impact(BaseModel):
    """What a fix changes."""

    changed_rows: int
    deleted_rows: int
    emptied_cells: int
    samples: list[CellChange] = []


class StepSummary(Impact):
    """A fix that was applied."""

    finding_id: str
    code: FindingCode
    columns: list[str]
    sql: list[str]


class SilverSummary(BaseModel):
    """Before and after of the silver layer."""

    table_name: str
    rows_before: int
    rows_after: int
    changed_rows: int
    deleted_rows: int
    emptied_cells: int
    score_before: QualityScore
    score_after: QualityScore
    steps: list[StepSummary]
