"""What the user decides about each finding."""

import datetime as dt
from collections import defaultdict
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


class TableDecision(BaseModel):
    """A decision and the finding it is about."""

    table_id: str
    finding_id: str
    request: DecisionRequest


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
    settled: bool = False
    """Another answer or question already covers every value this card asks about."""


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


def removes_totals(card: Card) -> bool:
    """Whether the user approved removing the total rows."""
    decision = card.decision
    if card.finding.code is not FindingCode.TOTAL_ROWS or decision is None:
        return False
    return decision.action is Action.ACCEPT or decision.option_id is FixId.DROP_TOTALS


def after_totals(finding: Finding) -> Finding:
    """The same finding, with what it would lose once the total rows are gone."""
    options = [
        option
        if option.loses_without_totals is None
        else option.model_copy(update={"loses": option.loses_without_totals})
        for option in finding.options
    ]
    return finding.model_copy(update={"options": options})


def safe_cards(diagnosis: Diagnosis) -> list[Card]:
    """Cards that can be accepted together without losing values or answering anything.

    Removing the total rows goes first: the rest counts on it.
    """

    def is_safe(card: Card) -> bool:
        option = card.finding.default_option
        return option is not None and not option.loses and not card.finding.needs_question

    pending = [card for card in diagnosis.cards if card.decision is None and not card.settled]
    safe = [card for card in pending if is_safe(card)]
    totals = [card for card in safe if card.finding.code is FindingCode.TOTAL_ROWS]
    if totals:
        safe = [c for c in pending if is_safe(Card(finding=after_totals(c.finding), decision=None))]
    return [*totals, *(card for card in safe if card not in totals)]


def _replaced(card: Card) -> tuple[str, frozenset[int]] | None:
    """The column whose old values an approved answer throws away, and in which rows."""
    decision = card.decision
    if decision is None or decision.action is Action.IGNORE:
        return None
    default = card.finding.default_option
    option = decision.option_id or (default.id if default else None)
    columns = card.finding.columns
    if option is FixId.RECOMPUTE_TOTAL:
        # Quantity, price and total: only the total is written.
        return columns[-1], card.finding.rows
    if option is FixId.CLEAR and len(columns) == 1:
        return columns[0], card.finding.rows
    return None


# Both ask whether a total is right; the total is the last of their columns.
_ASKS_ABOUT_TOTAL = frozenset({FindingCode.COHERENCE_TOTAL, FindingCode.TOTAL_LARGER})


def mark_settled(cards: list[Card]) -> list[Card]:
    """Don't ask about values that another answer already replaces, nor twice about one.

    For example, a total that is recomputed doesn't need a question about being unusual,
    and while its own question is open, "is it unusual?" would ask about the same cell.
    """
    replaced: defaultdict[str, set[int]] = defaultdict(set)
    asked: defaultdict[str, set[int]] = defaultdict(set)
    for card in cards:
        if found := _replaced(card):
            replaced[found[0]] |= found[1]
        if card.finding.code in _ASKS_ABOUT_TOTAL:
            asked[card.finding.columns[-1]] |= card.finding.rows

    def is_settled(card: Card) -> bool:
        finding = card.finding
        if card.decision is not None or len(finding.columns) != 1 or not finding.rows:
            return False
        column = finding.columns[0]
        return finding.rows <= replaced[column] or (
            finding.code is FindingCode.NUMBER_OUTLIER and finding.rows <= asked[column]
        )

    return [
        card.model_copy(update={"settled": True}) if is_settled(card) else card for card in cards
    ]


# About what a column means: the answer belongs to the company, not to one of its files.
ASKED_ONCE = frozenset({FindingCode.TAX_IN_TOTAL})


def ask_once(tables: list[Diagnosis]) -> list[Diagnosis]:
    """Show what a column means, asked or answered, only in the newest table that says it."""
    seen: set[tuple[object, ...]] = set()

    def settle(card: Card) -> Card:
        if card.finding.code not in ASKED_ONCE:
            return card
        decision = card.decision
        key = (card.finding.id, *((decision.action, decision.option_id) if decision else ()))
        if key in seen:
            return card.model_copy(update={"settled": True})
        seen.add(key)
        return card

    newest_first = [
        table.model_copy(update={"cards": [settle(card) for card in table.cards]})
        for table in reversed(tables)
    ]
    return newest_first[::-1]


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
