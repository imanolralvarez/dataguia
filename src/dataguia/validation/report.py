"""Run every rule over a table and compute its quality score."""

import datetime as dt
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from dataguia.ingestion.models import ColumnName
from dataguia.profiling.column import ColumnProfile, profile_column
from dataguia.profiling.table_kind import KindGuess, guess_table_kind
from dataguia.profiling.types import ValueType, fits_type
from dataguia.validation.context import Rule, TableContext
from dataguia.validation.models import (
    Finding,
    FindingCode,
    QualityScore,
    Severity,
    ValidationConfig,
)
from dataguia.validation.rules_rows import (
    check_coherence,
    check_duplicates,
    check_keys,
    check_totals,
    duplicate_row_numbers,
)
from dataguia.validation.rules_types import check_types
from dataguia.validation.rules_values import (
    check_catalogs,
    check_dates,
    check_numbers,
    check_variants,
    check_whitespace,
)

RULES: tuple[Rule, ...] = (
    check_totals,
    check_types,
    check_dates,
    check_numbers,
    check_whitespace,
    check_variants,
    check_catalogs,
    check_duplicates,
    check_keys,
    check_coherence,
)

# Findings that make the data inconsistent, even if each cell has a valid type.
_INCONSISTENT = frozenset(
    {
        FindingCode.TOTAL_ROWS,
        FindingCode.DATE_MIXED_FORMATS,
        FindingCode.DATE_EXCEL_SERIAL,
        FindingCode.DATE_FUTURE,
        FindingCode.DATE_TOO_OLD,
        FindingCode.NUMBER_NEGATIVE,
        FindingCode.NEGATIVE_STOCK,
        FindingCode.NUMBER_ZERO,
        FindingCode.TEXT_WHITESPACE,
        FindingCode.TEXT_VARIANTS,
        FindingCode.TEXT_SIMILAR,
        FindingCode.CATALOG_UNKNOWN,
        FindingCode.DUPLICATE_KEY,
        FindingCode.EMPTY_KEY,
        FindingCode.COHERENCE_TOTAL,
        FindingCode.TOTAL_LARGER,
        FindingCode.COHERENCE_DATES,
    }
)


@dataclass(frozen=True)
class TableReport:
    """Diagnosis of a table."""

    row_count: int
    columns: list[ColumnProfile]
    findings: list[Finding]
    score: QualityScore
    kind: KindGuess


def _ratio(part: int, whole: int) -> float:
    return part / whole if whole else 1.0


def _valid_cells(ctx: TableContext, profile: ColumnProfile) -> int:
    """Cells that fit the type the column should have."""
    expected = profile.final_type
    if expected is ValueType.CODE:
        # Codes can have any content, so there is nothing to check.
        return profile.vote.total
    if profile.conflicts and profile.concept:
        expected = profile.concept.type
    elif profile.vote.unclear and profile.concept is None:
        expected = profile.vote.candidate
    if expected is profile.vote.winner:
        return profile.vote.total - profile.vote.exception_rows
    fits = fits_type(profile.vote, expected)
    return sum(fits(value.strip()) for _, value in ctx.cells(profile.name))


def compute_score(ctx: TableContext, findings: Sequence[Finding]) -> QualityScore:
    """Weighted average of four simple questions:

    - completeness: how many cells have something?
    - validity: how many of those fit the type of their column?
    - uniqueness: how many rows are not copies of another?
    - consistency: how many rows have no contradictions or spelling variants?
    """
    rows = len(ctx.row_numbers)
    cells = rows * len(ctx.profiles)
    present = sum(p.rows - p.nulls for p in ctx.profiles)
    valid = sum(_valid_cells(ctx, p) for p in ctx.profiles)
    inconsistent = {row for f in findings if f.code in _INCONSISTENT for row in f.rows}
    parts = {
        "completeness": _ratio(present, cells),
        "validity": _ratio(valid, present),
        "uniqueness": _ratio(rows - len(duplicate_row_numbers(ctx)), rows),
        "consistency": _ratio(rows - len(inconsistent), rows),
    }
    weights = ctx.config.weights
    total = sum(value * weights[name] for name, value in parts.items())
    # Rounded down, so only a perfect table gets 100.
    return QualityScore(total=int(total * 100 + 1e-9), **{k: round(v, 4) for k, v in parts.items()})


def validate_table(
    columns: Sequence[ColumnName],
    data: Mapping[str, Sequence[str | None]],
    row_numbers: Sequence[int],
    config: ValidationConfig,
    today: dt.date,
) -> TableReport:
    """Diagnose a table of raw text. Pure function: same input, same report."""
    names = [c.technical for c in columns]
    profiles = [
        profile_column(c.technical, c.original, data[c.technical], config.type_threshold)
        for c in columns
    ]
    ctx = TableContext(profiles, data, row_numbers, config, today)
    findings = [finding for rule in RULES for finding in rule(ctx)]
    place = {number: i for i, number in enumerate(row_numbers)}
    for finding in findings:
        if finding.options:
            finding.examples = [
                example.model_copy(
                    update={"cells": {name: data[name][place[example.row]] for name in names}}
                )
                for example in finding.examples
            ]
    order = list(Severity)
    findings.sort(key=lambda f: (order.index(f.severity), -f.affected_rows, f.id))
    return TableReport(
        row_count=len(row_numbers),
        columns=profiles,
        findings=findings,
        score=compute_score(ctx, findings),
        kind=guess_table_kind(c.technical for c in columns),
    )
